"""Standalone checks with deterministic dependencies. Run in its own process."""
import asyncio
import logging
import sys
import unittest
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]


def module(name, **fields):
    m = ModuleType(name)
    vars(m).update(fields)
    sys.modules[name] = m
    if '.' in name:
        parent, child = name.rsplit('.', 1)
        setattr(sys.modules[parent], child, m)
    return m


for package in ['app', 'app.ingestion', 'app.services']:
    module(package, __path__=[str(ROOT.joinpath(*package.split('.')))])
module('app.config', settings=SimpleNamespace())
module('app.services.llm_service', LLMService=object, get_llm_service=lambda **kw: None)
module('app.services.embeddings', get_embedding_service=Mock())
module('app.services.vector_db', get_vector_db_client=Mock())
module('sqlalchemy')
module('sqlalchemy.orm', Session=object)
from app.services import rag_retriever as rag, top_k_retriever as top
from app.services.answer_generator import AnswerGenerator, RetrievedChunk
from app.services.retrieval_cross_checker import RetrievalCrossChecker
from app.services.retrieval_candidates import fetch_candidates


def chunk(doc, text, index=0):
    return RetrievedChunk(f'{doc}-{index}', doc, .91, text, 'document', index, doc, 10, metadata={})


class EvidenceTests(unittest.TestCase):
    def check_pair(self, a, b, expected, same_doc=False):
        pair = [chunk('doc1', a), chunk('doc1' if same_doc else 'doc2', b, 1)]
        generator = AnswerGenerator()
        validator = RetrievalCrossChecker()
        forward, flag = generator._detect_conflicts(pair)
        self.assertEqual(flag, expected)
        self.assertEqual(generator._detect_conflicts(pair[::-1]), (forward, flag))
        self.assertEqual(validator._detect_conflicts(pair[::-1]).conflicts, forward)

    def test_aligned(self):
        for x, y in [('Alerts disabled.', 'Alerts enabled.'),
                     ('Alerts are not enabled.', 'Alerts are enabled.'),
                     ('Export: ON', 'Export: off'),
                     ('Registration required.', 'Registration is not required.'),
                     ('Users can export.', 'Users cannot export.'),
                     ('Workers must wait.', 'Workers must not wait.'),
                     ('The timeout is 10 minutes.', 'The timeout is 2.5 minutes.'),
                     ('The daily rate is 5%.', 'The daily rate is 7%.')]:
            with self.subTest(x=x):
                self.check_pair(x, y, True)

    def test_unrelated_and_ambiguous(self):
        for x, y in [('Alerts enabled.', 'Logging disabled.'),
                     ('Notifications enabled in production.', 'Notifications disabled in testing.'),
                     ('Alerts not enabled.', 'Alerts disabled.'),
                     ('Alerts were enabled.', 'Alerts are disabled.'),
                     ('Members can edit.', 'Guests cannot edit.'),
                     ('Pricing is 2.0 hours.', 'Pricing is 2 hours.'),
                     ('The timeout is 2 days.', 'The timeout is 2 hours.'),
                     ('The office moved.', 'The engine is on.'),
                     ('Coffee was offered.', 'Onboarding starts today.'),
                     ('Alerts enabled. Alerts disabled.', 'Alerts disabled.'),
                     ('Alerts may be enabled.', 'Alerts disabled.')]:
            with self.subTest(x=x):
                self.check_pair(x, y, False)
        self.check_pair('Alerts enabled.', 'Alerts disabled.', False, same_doc=True)

    def test_questions_and_negated_actions(self):
        self.check_pair('Alerts enabled?', 'Alerts disabled.', False)
        self.check_pair('The timeout is 5 minutes?', 'The timeout is 7 minutes.', False)
        self.check_pair('Can I edit? Alerts enabled.', 'Alerts disabled.', True)
        self.check_pair('Operators can turn alerts on.', 'Operators cannot turn alerts on.', True)
        self.check_pair('Alerts must be enabled.', 'Alerts must not be enabled.', True)
        self.check_pair('Alerts must be enabled.', 'Alerts must be disabled.', True)

    def test_generator_path(self):
        gen = AnswerGenerator()
        pair = [chunk('a', 'Alerts enabled.'), chunk('b', 'Alerts disabled.')]
        self.assertTrue(gen._perform_cross_check('Alerts', pair).has_conflicts)
        self.assertFalse(AnswerGenerator(detect_conflicts=False)._perform_cross_check('Alerts', pair).has_conflicts)
        answer = asyncio.run(gen.generate('Alerts', []))
        self.assertEqual((answer.confidence_score, answer.citations, answer.tokens_used), (0, [], 0))


class CandidateTests(unittest.TestCase):
    def setUp(self):
        self.ws = uuid4()
        self.embed = rag.get_embedding_service.return_value = Mock()
        self.embed.get_dimension.return_value = 3
        self.embed.embed_query.return_value = [.1, .2, .3]
        self.store = rag.get_vector_db_client.return_value = Mock()
        self.store.resolve_collection_name.return_value = 'versioned'
        self.payload = dict(chunk_id='c', document_id='d', workspace_id=str(self.ws),
                            document_title='Policy', chunk_text='Dispatch queue retry interval',
                            metadata={'page_number': 4})
        self.good = dict(payload=self.payload, similarity=.91)
        self.store.search_similar.return_value = [self.good]

    def test_both_policies(self):
        self.store.search_similar.return_value = [
            dict(payload={**self.payload, 'workspace_id':'other', 'chunk_id':'wrong'}, similarity=.99),
            dict(payload={**self.payload, 'chunk_id':' '}, similarity=.97),
            dict(payload={**self.payload, 'chunk_id':'bad'}, similarity=float('nan')),
            self.good, self.good]
        for retriever, collection in [(rag.RAGRetriever(), str(self.ws)), (top.TopKRetriever(None), 'versioned')]:
            result = retriever.retrieve('Dispatch queue retry interval', self.ws, top_k=3)
            self.assertEqual([c.chunk_id for c in result.chunks], ['c'])
            self.assertEqual(result.chunks[0].metadata['citation_label'], 'Policy, page 4')
            call = self.store.search_similar.call_args.kwargs
            self.assertEqual((call['workspace_id'], call['collection_name'], call['limit']),
                             (str(self.ws), collection, 12))

    def test_malformed_neighbors_do_not_reach_ranking(self):
        bad = [{**self.payload, 'chunk_id': 'missing-scope'},
               {**self.payload, 'chunk_id': 'bad-text', 'chunk_text': {'value': 'dispatch'}},
               {**self.payload, 'chunk_id': 'bad-count', 'token_count': -1}]
        del bad[0]['workspace_id']
        self.store.search_similar.return_value = [dict(payload=p, similarity=.99) for p in bad] + [self.good]
        rows, _ = fetch_candidates(self.embed, self.store, variants=['dispatch'],
            workspace_id=str(self.ws), collection_name=str(self.ws), top_k=3, score_threshold=.35)
        self.assertEqual([row.chunk_id for row in rows], ['c'])

    def test_unavailable_is_distinct_from_no_hits(self):
        self.store.search_similar.return_value = []
        for reader in (rag.RAGRetriever(), top.TopKRetriever(None)):
            self.store.search_similar.side_effect = None
            self.assertEqual(reader.retrieve('dispatch', self.ws).chunks, [])
            self.store.search_similar.side_effect = TimeoutError('offline')
            with self.assertRaises(RuntimeError):
                reader.retrieve('dispatch', self.ws)

    def test_nonfinite_embedding(self):
        self.embed.embed_query.return_value = [1, 2, float('nan')]
        with self.assertRaises(RuntimeError):
            top.TopKRetriever(None).retrieve('dispatch', self.ws)
        self.store.search_similar.assert_not_called()

    def test_strict_threshold(self):
        result = top.TopKRetriever(None).retrieve('dispatch', self.ws, similarity_threshold=.92)
        self.assertEqual(result.chunks, [])

    def test_best_variant(self):
        self.store.search_similar.side_effect = [[self.good], [dict(self.good, similarity=.95)]]
        rows, dim = fetch_candidates(self.embed, self.store, variants=['one','two'],
            workspace_id=str(self.ws), collection_name=str(self.ws), top_k=1, score_threshold=.35)
        self.assertEqual((dim,len(rows),rows[0].similarity,rows[0].metadata['best_variant']), (3,1,.95,'two'))

    def test_bad_dimension(self):
        self.embed.embed_query.return_value = [1]
        with self.assertRaisesRegex(RuntimeError, 'dimension'):
            rag.RAGRetriever().retrieve('x', self.ws)
        self.store.search_similar.assert_not_called()

    def test_reranked_stats(self):
        self.store.search_similar.return_value = [self.good,
            dict(payload={**self.payload,'chunk_id':'c2','document_id':'d2'},similarity=.82)]
        result = top.TopKRetriever(None).retrieve_with_reranking('dispatch', self.ws, 1, 'diversity')
        self.assertEqual((result.total_retrieved, result.average_similarity), (1,.91))


if __name__ == '__main__':
    logging.disable(logging.WARNING)
    unittest.main()
