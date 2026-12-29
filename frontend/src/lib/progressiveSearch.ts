// A request may complete after cancellation even when fetch received the signal.
export type SearchPart<T> =
  | { status: 'pending' }
  | { status: 'ready'; value: T }
  | { status: 'failed' };

export async function loadSearchPart<T>(
  signal: AbortSignal,
  fetchPart: (signal: AbortSignal) => Promise<T>,
  publish: (part: SearchPart<T>) => void,
): Promise<void> {
  if (signal.aborted) return;
  publish({ status: 'pending' });
  let value: T;
  try {
    value = await fetchPart(signal);
  } catch {
    if (!signal.aborted) publish({ status: 'failed' });
    return;
  }
  if (!signal.aborted) publish({ status: 'ready', value });
}
