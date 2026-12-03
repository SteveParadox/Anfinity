"""SQLAlchemy models for PostgreSQL."""
from datetime import datetime
from typing import List, Optional
from enum import Enum as PyEnum
import uuid
import sqlalchemy as sa

from sqlalchemy import (
    Column, String, DateTime, ForeignKey, Integer, Boolean,
    JSON, Text, Enum, Float, Index, UniqueConstraint, CheckConstraint
)
from sqlalchemy import Enum as SAEnum
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import relationship, declarative_base
from sqlalchemy.sql import func

Base = declarative_base()


def _enum_values(enum_cls):
    """Persist enum values in PostgreSQL instead of Python enum member names."""
    return [member.value for member in enum_cls]


class DocumentStatus(str, PyEnum):
    """Document processing status."""
    PENDING = "pending"
    PROCESSING = "processing"
    INDEXED = "indexed"
    FAILED = "failed"
    DELETED = "deleted"


class SourceType(str, PyEnum):
    """Document source types."""
    UPLOAD = "upload"
    SLACK = "slack"
    NOTION = "notion"
    GDRIVE = "gdrive"
    GITHUB = "github"
    EMAIL = "email"
    WEB_CLIP = "web_clip"


class ChunkStatus(str, PyEnum):
    """Chunk embedding processing status."""
    PENDING = "pending"      # Chunk created, waiting for embedding
    EMBEDDED = "embedded"    # Embedding successfully created
    FAILED = "failed"        # Embedding generation failed


class WorkspaceRole(str, PyEnum):
    """Workspace member roles."""
    OWNER = "owner"      # Full control over workspace
    ADMIN = "admin"      # Can manage members and settings
    MEMBER = "member"    # Can create and edit documents
    VIEWER = "viewer"    # Read-only access


class WorkspaceSection(str, PyEnum):
    """Workspace permission sections."""
    WORKSPACE = "workspace"
    SETTINGS = "settings"
    MEMBERS = "members"
    DOCUMENTS = "documents"
    NOTES = "notes"
    SEARCH = "search"
    KNOWLEDGE_GRAPH = "knowledge_graph"
    CHAT = "chat"
    WORKFLOWS = "workflows"


class BillingPlan(str, PyEnum):
    """Workspace billing plans."""

    free = "free"
    pro = "pro"
    team = "team"
    enterprise = "enterprise"


class BillingInterval(str, PyEnum):
    """Subscription cadence."""

    monthly = "monthly"
    annual = "annual"


class BillingStatus(str, PyEnum):
    """Workspace subscription lifecycle."""

    active = "active"
    trialing = "trialing"
    past_due = "past_due"
    canceled = "canceled"
    unpaid = "unpaid"
    incomplete = "incomplete"


billing_plan_enum = SAEnum(
    BillingPlan,
    name="billingplan",
    values_callable=_enum_values,
    validate_strings=True,
    native_enum=False,
)

billing_interval_enum = SAEnum(
    BillingInterval,
    name="billinginterval",
    values_callable=_enum_values,
    validate_strings=True,
    native_enum=False,
)

billing_status_enum = SAEnum(
    BillingStatus,
    name="billingstatus",
    values_callable=_enum_values,
    validate_strings=True,
    native_enum=False,
)


class NoteCollaborationRole(str, PyEnum):
    """Note-scoped collaboration roles."""

    VIEWER = "viewer"
    EDITOR = "editor"


class NoteInviteStatus(str, PyEnum):
    """Lifecycle states for note collaboration invites."""

    PENDING = "pending"
    ACCEPTED = "accepted"
    REVOKED = "revoked"
    EXPIRED = "expired"


class ApprovalWorkflowStatus(str, PyEnum):
    """Strict approval workflow lifecycle for workspace-backed notes."""

    DRAFT = "draft"
    SUBMITTED = "submitted"
    NEEDS_CHANGES = "needs_changes"
    APPROVED = "approved"
    REJECTED = "rejected"
    CANCELLED = "cancelled"


class ApprovalWorkflowPriority(str, PyEnum):
    """Priority levels for approval workflow items."""

    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"
    CRITICAL = "critical"


class UserNotificationType(str, PyEnum):
    """Durable in-app notification types."""

    AUTOMATION = "automation"
    NOTE_COMMENT = "note_comment"
    COMMENT_MENTION = "comment_mention"
    COMMENT_REPLY = "comment_reply"
    APPROVAL_SUBMITTED = "approval_submitted"
    APPROVAL_APPROVED = "approval_approved"
    APPROVAL_REJECTED = "approval_rejected"
    APPROVAL_NEEDS_CHANGES = "approval_needs_changes"


class NoteCommentReactionType(str, PyEnum):
    """Allowed reaction types for note comments."""

    THUMBS_UP = "thumbs_up"
    HEART = "heart"
    LAUGH = "laugh"
    HOORAY = "hooray"
    EYES = "eyes"
    ROCKET = "rocket"


class ThinkingSessionPhase(str, PyEnum):
    """Live Thinking Session state machine phases."""

    WAITING = "waiting"
    GATHERING = "gathering"
    SYNTHESIZING = "synthesizing"
    REFINING = "refining"
    COMPLETED = "completed"


class ThinkingSynthesisStatus(str, PyEnum):
    """Synthesis run lifecycle for Live Thinking Sessions."""

    PENDING = "pending"
    STREAMING = "streaming"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class GraphNodeType(str, PyEnum):
    """Knowledge graph node types."""

    WORKSPACE = "workspace"
    NOTE = "note"
    DOCUMENT = "document"
    ENTITY = "entity"
    TAG = "tag"


class GraphEdgeType(str, PyEnum):
    """Knowledge graph edge types."""

    WORKSPACE_CONTAINS_NOTE = "workspace_contains_note"
    WORKSPACE_CONTAINS_DOCUMENT = "workspace_contains_document"
    NOTE_MENTIONS_ENTITY = "note_mentions_entity"
    NOTE_HAS_TAG = "note_has_tag"
    NOTE_LINKS_NOTE = "note_links_note"
    NOTE_RELATED_NOTE = "note_related_note"
    DOCUMENT_MENTIONS_ENTITY = "document_mentions_entity"
    DOCUMENT_HAS_TAG = "document_has_tag"
    ENTITY_CO_OCCURS_WITH_ENTITY = "entity_co_occurs_with_entity"
    TAG_CO_OCCURS_WITH_TAG = "tag_co_occurs_with_tag"


graph_node_type_enum = Enum(
    GraphNodeType,
    name="graphnodetype",
    values_callable=_enum_values,
    validate_strings=True,
)

graph_edge_type_enum = Enum(
    GraphEdgeType,
    name="graphedgetype",
    values_callable=_enum_values,
    validate_strings=True,
)


class Workspace(Base):
    """Workspace model for multi-tenancy."""
    __tablename__ = "workspaces"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String(255), nullable=False)
    slug = Column(String(255), nullable=True, unique=True, index=True)
    description = Column(Text, nullable=True)
    owner_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    
    # Settings
    settings = Column(JSONB, default=dict)
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    
    # Relationships
    owner = relationship("User", back_populates="owned_workspaces")
    members = relationship("WorkspaceMember", back_populates="workspace")
    documents = relationship("Document", back_populates="workspace")
    notes = relationship("Note", back_populates="workspace")
    automations = relationship("Automation", back_populates="workspace", cascade="all, delete-orphan")
    competitive_sources = relationship("CompetitiveSource", back_populates="workspace", cascade="all, delete-orphan")
    thinking_sessions = relationship("ThinkingSession", back_populates="workspace", cascade="all, delete-orphan")


class User(Base):
    """User model."""
    __tablename__ = "users"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    email = Column(String(255), unique=True, nullable=False, index=True)
    hashed_password = Column(String(255), nullable=True)
    password_reset_digest = Column(String(64), unique=True)
    password_reset_expires_at = Column(DateTime(timezone=True))
    password_reset_requested_at = Column(DateTime(timezone=True))
    session_version = Column(String(32))
    full_name = Column(String(255), nullable=True)
    
    # OAuth providers
    google_id = Column(String(255), unique=True, nullable=True)
    github_id = Column(String(255), unique=True, nullable=True)
    
    # Settings
    is_active = Column(Integer, default=1)
    is_superuser = Column(Integer, default=0)
    settings = Column(JSONB, default=dict)
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    
    # Relationships
    owned_workspaces = relationship("Workspace", back_populates="owner")
    workspace_memberships = relationship("WorkspaceMember", back_populates="user")
    connectors = relationship("Connector", back_populates="user")
    owned_notes = relationship(
        "Note",
        foreign_keys="Note.user_id",
        back_populates="owner",
    )
    note_collaborations = relationship(
        "NoteCollaborator",
        foreign_keys="NoteCollaborator.user_id",
        back_populates="user",
    )
    granted_note_collaborations = relationship(
        "NoteCollaborator",
        foreign_keys="NoteCollaborator.granted_by_user_id",
        back_populates="granted_by",
    )
    sent_note_invites = relationship(
        "NoteInvite",
        foreign_keys="NoteInvite.inviter_user_id",
        back_populates="inviter",
    )
    targeted_note_invites = relationship(
        "NoteInvite",
        foreign_keys="NoteInvite.invitee_user_id",
        back_populates="invitee_user",
    )
    authored_note_comments = relationship(
        "NoteComment",
        foreign_keys="NoteComment.author_user_id",
        back_populates="author",
    )
    submitted_note_approvals = relationship(
        "Note",
        foreign_keys="Note.approval_submitted_by_user_id",
        back_populates="approval_submitted_by",
    )
    decided_note_approvals = relationship(
        "Note",
        foreign_keys="Note.approval_decided_by_user_id",
        back_populates="approval_decided_by",
    )
    note_approval_transitions = relationship(
        "NoteApprovalTransition",
        foreign_keys="NoteApprovalTransition.actor_user_id",
        back_populates="actor",
    )
    resolved_note_comments = relationship(
        "NoteComment",
        foreign_keys="NoteComment.resolved_by_user_id",
        back_populates="resolved_by",
    )
    comment_mentions = relationship(
        "NoteCommentMention",
        foreign_keys="NoteCommentMention.mentioned_user_id",
        back_populates="mentioned_user",
    )
    comment_reactions = relationship(
        "NoteCommentReaction",
        foreign_keys="NoteCommentReaction.user_id",
        back_populates="user",
    )
    notifications = relationship(
        "UserNotification",
        foreign_keys="UserNotification.user_id",
        back_populates="user",
    )
    triggered_notifications = relationship(
        "UserNotification",
        foreign_keys="UserNotification.actor_user_id",
        back_populates="actor",
    )


class WorkspaceMember(Base):
    """Workspace membership model."""
    __tablename__ = "workspace_members"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    workspace_id = Column(UUID(as_uuid=True), ForeignKey("workspaces.id"), nullable=False)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    role = Column(Enum(WorkspaceRole), default=WorkspaceRole.MEMBER, nullable=False)
    
    # Timestamps
    joined_at = Column(DateTime(timezone=True), server_default=func.now())
    
    # Relationships
    workspace = relationship("Workspace", back_populates="members")
    user = relationship("User", back_populates="workspace_memberships")
    
    __table_args__ = (
        UniqueConstraint('workspace_id', 'user_id', name='unique_workspace_member'),
    )


class WorkspaceBillingProfile(Base):
    """Workspace-scoped billing and subscription state."""

    __tablename__ = "workspace_billing_profiles"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    workspace_id = Column(UUID(as_uuid=True), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, unique=True, index=True)
    plan = Column(billing_plan_enum, nullable=False, default=BillingPlan.free, index=True)
    billing_interval = Column(billing_interval_enum, nullable=False, default=BillingInterval.monthly, index=True)
    status = Column(billing_status_enum, nullable=False, default=BillingStatus.active, index=True)
    stripe_customer_id = Column(String(255), nullable=True, index=True)
    stripe_subscription_id = Column(String(255), nullable=True, index=True)
    stripe_price_id = Column(String(255), nullable=True, index=True)
    currency = Column(String(8), nullable=False, default="usd")
    period_start = Column(DateTime(timezone=True), nullable=True)
    period_end = Column(DateTime(timezone=True), nullable=True)
    cancel_at_period_end = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), index=True)

    workspace = relationship("Workspace", lazy="joined")

    __table_args__ = (
        CheckConstraint(
            "plan IN ('free', 'pro', 'team', 'enterprise')",
            name="ck_workspace_billing_profiles_plan",
        ),
        CheckConstraint(
            "billing_interval IN ('monthly', 'annual')",
            name="ck_workspace_billing_profiles_billing_interval",
        ),
        CheckConstraint(
            "status IN ('active', 'trialing', 'past_due', 'canceled', 'unpaid', 'incomplete')",
            name="ck_workspace_billing_profiles_status",
        ),
    )


class UsageCounter(Base):
    """Workspace usage meters tracked per billing period and metric."""

    __tablename__ = "usage_counters"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    workspace_id = Column(UUID(as_uuid=True), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    metric_key = Column(String(120), nullable=False, index=True)
    period_start = Column(DateTime(timezone=True), nullable=False, index=True)
    period_end = Column(DateTime(timezone=True), nullable=False, index=True)
    usage_count = Column(Integer, nullable=False, default=0)
    included_limit = Column(Integer, nullable=True)
    overage_rate_cents = Column(Integer, nullable=True)
    unit_label = Column(String(64), nullable=True)
    counter_metadata = Column("metadata", JSONB, default=dict)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), index=True)

    workspace = relationship("Workspace", lazy="joined")

    __table_args__ = (
        UniqueConstraint(
            "workspace_id",
            "metric_key",
            "period_start",
            "period_end",
            name="uq_usage_counter_workspace_metric_period",
        ),
        Index("idx_usage_counters_workspace_metric", "workspace_id", "metric_key"),
        Index("idx_usage_counters_workspace_period", "workspace_id", "period_start", "period_end"),
    )


class WorkspacePermissionOverride(Base):
    """Per-user permission overrides layered on top of workspace role defaults."""
    __tablename__ = "workspace_permission_overrides"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    workspace_id = Column(UUID(as_uuid=True), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    section = Column(Enum(WorkspaceSection), nullable=False, index=True)

    can_view = Column(Boolean, nullable=True)
    can_create = Column(Boolean, nullable=True)
    can_update = Column(Boolean, nullable=True)
    can_delete = Column(Boolean, nullable=True)
    can_manage = Column(Boolean, nullable=True)

    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), index=True)

    __table_args__ = (
        UniqueConstraint("workspace_id", "user_id", "section", name="uq_workspace_permission_override_scope"),
        Index("idx_workspace_permission_override_lookup", "workspace_id", "user_id", "section"),
    )


class Document(Base):
    """Document model for storing metadata."""
    __tablename__ = "documents"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    workspace_id = Column(UUID(as_uuid=True), ForeignKey("workspaces.id"), nullable=False, index=True)
    
    # Content
    title = Column(String(500), nullable=False)
    content_hash = Column(String(64), nullable=True, index=True)  # For deduplication
    
    # Source
    source_type = Column(Enum(SourceType), nullable=False, default=SourceType.UPLOAD)
    source_metadata = Column(JSONB, default=dict)  # Original source info
    
    # Storage
    storage_path = Column(String(500), nullable=True)  # S3 path
    storage_url = Column(String(1000), nullable=True)  # Presigned URL
    
    # Status
    status = Column(Enum(DocumentStatus), default=DocumentStatus.PENDING, index=True)
    
    # Processing
    processed_at = Column(DateTime(timezone=True), nullable=True)
    token_count = Column(Integer, default=0)
    chunk_count = Column(Integer, default=0)
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    
    # Relationships
    workspace = relationship("Workspace", back_populates="documents")
    chunks = relationship("Chunk", back_populates="document", cascade="all, delete-orphan")
    ingestion_logs = relationship("IngestionLog", back_populates="document", cascade="all, delete-orphan")
    
    # Indexes
    __table_args__ = (
        Index('idx_document_workspace_status', 'workspace_id', 'status'),
    )


class Chunk(Base):
    """Text chunk model."""
    __tablename__ = "chunks"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    document_id = Column(UUID(as_uuid=True), ForeignKey("documents.id"), nullable=False, index=True)
    
    # Content
    chunk_index = Column(Integer, nullable=False)
    text = Column(Text, nullable=False)
    token_count = Column(Integer, default=0)
    
    # Context
    context_before = Column(Text, nullable=True)  # Previous chunk snippet
    context_after = Column(Text, nullable=True)   # Next chunk snippet
    
    # Metadata
    chunk_metadata = Column(JSONB, default=dict)  # Page num, section, etc.
    
    # Embedding Status (for idempotency on retry)
    chunk_status = Column(Enum(ChunkStatus), default=ChunkStatus.PENDING, nullable=False, index=True)
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    
    # Relationships
    document = relationship("Document", back_populates="chunks")
    embedding = relationship(
        "Embedding",
        back_populates="chunk",
        uselist=False,
        cascade="all, delete-orphan",
        single_parent=True,
    )
    
    __table_args__ = (
        UniqueConstraint('document_id', 'chunk_index', name='unique_chunk_index'),
        Index('idx_chunk_document', 'document_id', 'chunk_index'),
        Index('idx_chunk_status', 'chunk_status'),
    )


class Embedding(Base):
    """Embedding metadata model."""
    __tablename__ = "embeddings"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    chunk_id = Column(UUID(as_uuid=True), ForeignKey("chunks.id", ondelete="CASCADE"), nullable=False, unique=True)
    
    # Vector DB reference
    vector_id = Column(String(255), nullable=False, index=True)  # Qdrant point ID
    collection_name = Column(String(255), nullable=False)
    
    # Model info
    model_used = Column(String(255), nullable=False)
    embedding_dimension = Column(Integer, nullable=False)
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    
    # Relationships
    chunk = relationship("Chunk", back_populates="embedding")


class IngestionLog(Base):
    """Ingestion audit log."""
    __tablename__ = "ingestion_logs"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    document_id = Column(UUID(as_uuid=True), ForeignKey("documents.id"), nullable=False, index=True)
    
    # Log details
    status = Column(Enum(DocumentStatus), nullable=False)
    stage = Column(String(100), nullable=True)  # parsing, chunking, embedding, indexing
    message = Column(Text, nullable=True)
    error_message = Column(Text, nullable=True)
    
    # Performance metrics
    duration_ms = Column(Integer, nullable=True)
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    
    # Relationships
    document = relationship("Document", back_populates="ingestion_logs")
    
    # Indexes
    __table_args__ = (
        Index('idx_ingestion_log_document', 'document_id', 'created_at'),
    )


class Connector(Base):
    """External connector configuration."""
    __tablename__ = "connectors"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    workspace_id = Column(UUID(as_uuid=True), ForeignKey("workspaces.id"), nullable=False)
    
    # Connector type
    connector_type = Column(String(50), nullable=False)  # slack, notion, gdrive, github
    
    # OAuth tokens (encrypted)
    access_token = Column(Text, nullable=True)
    refresh_token = Column(Text, nullable=True)
    token_expires_at = Column(DateTime(timezone=True), nullable=True)
    scopes = Column(JSONB, default=list)
    external_account_id = Column(String(255), nullable=True, index=True)
    external_account_metadata = Column(JSONB, default=dict)
    
    # Configuration
    config = Column(JSONB, default=dict)  # Channel IDs, folders, etc.
    
    # Status
    is_active = Column(Integer, default=1)
    sync_status = Column(String(50), nullable=False, default="idle", index=True)
    last_sync_at = Column(DateTime(timezone=True), nullable=True)
    last_sync_started_at = Column(DateTime(timezone=True), nullable=True)
    last_sync_completed_at = Column(DateTime(timezone=True), nullable=True)
    last_sync_error = Column(Text, nullable=True)
    sync_cursor = Column(JSONB, default=dict)
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    
    # Relationships
    user = relationship("User", back_populates="connectors")
    workspace = relationship("Workspace")
    sync_items = relationship("IntegrationSyncItem", back_populates="connector", cascade="all, delete-orphan")
    
    __table_args__ = (
        UniqueConstraint('workspace_id', 'connector_type', name='unique_workspace_connector'),
    )


class IntegrationSyncItem(Base):
    """Provider external item mapped to local app state for idempotent syncs."""

    __tablename__ = "integration_sync_items"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    connector_id = Column(UUID(as_uuid=True), ForeignKey("connectors.id", ondelete="CASCADE"), nullable=False, index=True)
    workspace_id = Column(UUID(as_uuid=True), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    provider = Column(String(50), nullable=False, index=True)

    external_type = Column(String(50), nullable=False, index=True)  # page, gmail_message, calendar_event
    external_id = Column(String(512), nullable=False)
    external_updated_at = Column(DateTime(timezone=True), nullable=True)

    local_note_id = Column(UUID(as_uuid=True), ForeignKey("notes.id", ondelete="SET NULL"), nullable=True, index=True)
    local_document_id = Column(UUID(as_uuid=True), ForeignKey("documents.id", ondelete="SET NULL"), nullable=True, index=True)

    source_hash = Column(String(64), nullable=True, index=True)
    sync_direction = Column(String(20), nullable=False, default="pull")  # pull, push, linked
    sync_status = Column(String(50), nullable=False, default="synced", index=True)
    last_error = Column(Text, nullable=True)
    item_metadata = Column("metadata", JSONB, default=dict)

    first_seen_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False, index=True)
    last_seen_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False, index=True)
    last_synced_at = Column(DateTime(timezone=True), nullable=True, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    connector = relationship("Connector", back_populates="sync_items")
    workspace = relationship("Workspace")
    local_note = relationship("Note", foreign_keys=[local_note_id])
    local_document = relationship("Document", foreign_keys=[local_document_id])

    __table_args__ = (
        UniqueConstraint("connector_id", "external_type", "external_id", name="uq_integration_sync_item_external"),
        Index("idx_integration_sync_items_provider_seen", "provider", "last_seen_at"),
        Index("idx_integration_sync_items_workspace_provider", "workspace_id", "provider", "external_type"),
        Index("idx_integration_sync_items_note_provider", "local_note_id", "provider"),
    )


class CompetitiveSource(Base):
    """Workspace-scoped competitor page monitored for content changes."""

    __tablename__ = "competitive_sources"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    workspace_id = Column(UUID(as_uuid=True), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    created_by_user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)

    name = Column(String(255), nullable=False)
    url = Column(String(1000), nullable=False)
    is_active = Column(Boolean, nullable=False, default=True, index=True)
    check_interval_minutes = Column(Integer, nullable=False, default=1440)

    last_content_hash = Column(String(64), nullable=True, index=True)
    last_processed_hash = Column(String(64), nullable=True, index=True)
    last_successful_fetch_at = Column(DateTime(timezone=True), nullable=True, index=True)
    last_checked_at = Column(DateTime(timezone=True), nullable=True, index=True)
    last_changed_at = Column(DateTime(timezone=True), nullable=True, index=True)
    last_error = Column(Text, nullable=True)

    run_status = Column(String(50), nullable=False, default="idle", index=True)
    lease_until = Column(DateTime(timezone=True), nullable=True, index=True)
    config = Column(JSONB, nullable=False, default=dict)

    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False, index=True)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False, index=True)

    workspace = relationship("Workspace", back_populates="competitive_sources")
    created_by = relationship("User", foreign_keys=[created_by_user_id])
    snapshots = relationship("CompetitiveSnapshot", back_populates="source", cascade="all, delete-orphan")
    analyses = relationship("CompetitiveAnalysis", back_populates="source", cascade="all, delete-orphan")

    __table_args__ = (
        UniqueConstraint("workspace_id", "url", name="uq_competitive_sources_workspace_url"),
        Index("idx_competitive_sources_due", "is_active", "last_checked_at"),
        Index("idx_competitive_sources_workspace_active", "workspace_id", "is_active"),
    )


class CompetitiveSnapshot(Base):
    """A single extraction attempt for a competitive source."""

    __tablename__ = "competitive_snapshots"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_id = Column(UUID(as_uuid=True), ForeignKey("competitive_sources.id", ondelete="CASCADE"), nullable=False, index=True)
    workspace_id = Column(UUID(as_uuid=True), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)

    url = Column(String(1000), nullable=False)
    reader_url = Column(String(1500), nullable=True)
    content_hash = Column(String(64), nullable=True, index=True)
    extraction_status = Column(String(50), nullable=False, index=True)
    is_changed = Column(Boolean, nullable=False, default=False, index=True)
    normalized_content = Column(Text, nullable=True)
    content_length = Column(Integer, nullable=False, default=0)
    error_message = Column(Text, nullable=True)

    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False, index=True)

    source = relationship("CompetitiveSource", back_populates="snapshots")
    workspace = relationship("Workspace")

    __table_args__ = (
        Index("idx_competitive_snapshots_source_hash", "source_id", "content_hash"),
        Index("idx_competitive_snapshots_source_created", "source_id", "created_at"),
    )


class CompetitiveAnalysis(Base):
    """Structured strategic analysis for a changed competitive snapshot."""

    __tablename__ = "competitive_analyses"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_id = Column(UUID(as_uuid=True), ForeignKey("competitive_sources.id", ondelete="CASCADE"), nullable=False, index=True)
    snapshot_id = Column(UUID(as_uuid=True), ForeignKey("competitive_snapshots.id", ondelete="CASCADE"), nullable=False, index=True)
    previous_snapshot_id = Column(UUID(as_uuid=True), ForeignKey("competitive_snapshots.id", ondelete="SET NULL"), nullable=True, index=True)
    workspace_id = Column(UUID(as_uuid=True), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)

    content_hash = Column(String(64), nullable=False, index=True)
    previous_content_hash = Column(String(64), nullable=True, index=True)
    diff_payload = Column(JSONB, nullable=False, default=dict)
    analysis_payload = Column(JSONB, nullable=False, default=dict)
    findings = Column(JSONB, nullable=False, default=list)
    headline_summary = Column(Text, nullable=True)

    overall_urgency = Column(Float, nullable=False, default=0.0, index=True)
    urgency_label = Column(String(50), nullable=False, default="low", index=True)
    should_trigger_immediate_workflow = Column(Boolean, nullable=False, default=False, index=True)
    workflow_dispatch_status = Column(String(50), nullable=False, default="not_required", index=True)
    slack_dispatch_status = Column(String(50), nullable=False, default="not_required", index=True)
    alert_dedupe_key = Column(String(128), nullable=True, unique=True, index=True)

    model_used = Column(String(100), nullable=True)
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False, index=True)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False, index=True)

    source = relationship("CompetitiveSource", back_populates="analyses")
    snapshot = relationship("CompetitiveSnapshot", foreign_keys=[snapshot_id])
    previous_snapshot = relationship("CompetitiveSnapshot", foreign_keys=[previous_snapshot_id])
    workspace = relationship("Workspace")

    __table_args__ = (
        UniqueConstraint("source_id", "content_hash", name="uq_competitive_analyses_source_hash"),
        Index("idx_competitive_analyses_workspace_created", "workspace_id", "created_at"),
        Index("idx_competitive_analyses_source_urgency", "source_id", "overall_urgency"),
    )


class Query(Base):
    """User query history."""
    __tablename__ = "queries"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    workspace_id = Column(UUID(as_uuid=True), ForeignKey("workspaces.id"), nullable=False, index=True)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    
    # Query content
    query_text = Column(Text, nullable=False)
    
    # Performance metrics
    response_time_ms = Column(Integer, nullable=True)
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    
    # Relationships
    answers = relationship("Answer", back_populates="query", cascade="all, delete-orphan")


class Answer(Base):
    """AI-generated answer to a query."""
    __tablename__ = "answers"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    query_id = Column(UUID(as_uuid=True), ForeignKey("queries.id"), nullable=False, index=True)
    workspace_id = Column(UUID(as_uuid=True), ForeignKey("workspaces.id"), nullable=False, index=True)
    
    # Answer content
    answer_text = Column(Text, nullable=False)
    confidence_score = Column(Float, nullable=False)
    
    # Sources
    sources = Column(JSONB, default=list)  # List of {chunk_id, document_id, similarity}
    
    # LLM info
    model_used = Column(String(100), nullable=True)
    tokens_used = Column(Integer, nullable=True)
    
    # Verification status
    verification_status = Column(String(20), default="pending")  # pending, verified, rejected
    verified_by = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)
    verified_at = Column(DateTime(timezone=True), nullable=True)
    verification_comment = Column(Text, nullable=True)
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    
    # Relationships
    query = relationship("Query", back_populates="answers")
    feedback = relationship("Feedback", back_populates="answer", cascade="all, delete-orphan")


class Verification(Base):
    """Answer verification record."""
    __tablename__ = "verifications"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    answer_id = Column(UUID(as_uuid=True), ForeignKey("answers.id"), nullable=False, index=True)
    workspace_id = Column(UUID(as_uuid=True), ForeignKey("workspaces.id"), nullable=False, index=True)
    verified_by = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    
    # Verification details
    status = Column(String(20), nullable=False)  # approved, rejected
    comment = Column(Text, nullable=True)
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class Feedback(Base):
    """User feedback on answers."""
    __tablename__ = "feedback"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    answer_id = Column(UUID(as_uuid=True), ForeignKey("answers.id"), nullable=False, index=True)
    workspace_id = Column(UUID(as_uuid=True), ForeignKey("workspaces.id"), nullable=False, index=True)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    
    # Feedback content
    rating = Column(Integer, nullable=False)  # 1-5
    comment = Column(Text, nullable=True)
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    
    # Relationships
    answer = relationship("Answer", back_populates="feedback")
    
    __table_args__ = (
        Index('idx_feedback_answer', 'answer_id', 'created_at'),
    )


class AuditEvent(Base):
    """Immutable audit events written to the append-only audit_log table."""

    __tablename__ = "audit_log"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False, index=True)

    actor_user_id = Column(UUID(as_uuid=True), nullable=True, index=True)
    workspace_id = Column(UUID(as_uuid=True), nullable=True, index=True)
    note_id = Column(UUID(as_uuid=True), nullable=True, index=True)
    target_user_id = Column(UUID(as_uuid=True), nullable=True, index=True)

    action_type = Column(String(100), nullable=False, index=True)
    entity_type = Column(String(50), nullable=False, index=True)
    entity_id = Column(String(255), nullable=True, index=True)

    metadata_json = Column(JSONB, nullable=False, default=dict)
    request_id = Column(String(255), nullable=True, index=True)
    session_id = Column(String(255), nullable=True, index=True)
    source = Column(String(100), nullable=True, index=True)
    ip_address = Column(String(45), nullable=True)
    user_agent = Column(String(500), nullable=True)

    __table_args__ = (
        Index("idx_audit_log_workspace_created_at", "workspace_id", "created_at"),
        Index("idx_audit_log_actor_created_at", "actor_user_id", "created_at"),
        Index("idx_audit_log_note_created_at", "note_id", "created_at"),
        Index("idx_audit_log_action_created_at", "action_type", "created_at"),
        Index("idx_audit_log_entity_lookup", "entity_type", "entity_id", "created_at"),
    )


class Automation(Base):
    """Workspace-scoped trigger/action automation configuration."""

    __tablename__ = "automations"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    workspace_id = Column(UUID(as_uuid=True), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    created_by_user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)

    name = Column(String(255), nullable=False)
    trigger_type = Column(String(100), nullable=False, index=True)
    conditions = Column(JSONB, nullable=False, default=list)
    actions = Column(JSONB, nullable=False, default=list)
    enabled = Column(Boolean, nullable=False, default=True, index=True)

    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False, index=True)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False, index=True)

    workspace = relationship("Workspace", back_populates="automations")
    created_by = relationship("User", foreign_keys=[created_by_user_id], lazy="joined")

    __table_args__ = (
        Index("idx_automations_workspace_trigger_enabled", "workspace_id", "trigger_type", "enabled"),
        Index("idx_automations_workspace_updated", "workspace_id", "updated_at"),
    )


class Note(Base):
    """User notes model (for frontend integration)."""
    __tablename__ = "notes"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    workspace_id = Column(UUID(as_uuid=True), ForeignKey("workspaces.id"), nullable=True)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    
    # Content
    title = Column(String(500), nullable=False)
    content = Column(Text, nullable=False)
    summary = Column(Text, nullable=True)
    
    # Note type (note, web-clip, document, voice, ai-generated)
    note_type = Column(String(50), default='note', nullable=False)
    
    # AI features
    ai_generated = Column(Integer, default=0)
    confidence_score = Column(Float, nullable=True)
    
    # Embedding for semantic similarity (pgvector)
    # From 'embed_note' function or during note creation
    # Stores 1536D OpenAI embeddings as JSON (~20-25KB when serialized)
    embedding = Column(Text, nullable=True)  # Changed from String(10000) to Text for larger embeddings
    
    # Content metrics
    word_count = Column(Integer, default=0)
    
    # Tags (stored as JSON array)
    tags = Column(JSONB, default=list)
    
    # Connections to other notes
    connections = Column(JSONB, default=list)  # Array of note IDs
    
    # Source
    source_url = Column(String(1000), nullable=True)

    # Approval workflow
    approval_status = Column(
        Enum(
            ApprovalWorkflowStatus,
            name="approvalworkflowstatus",
            values_callable=_enum_values,
            validate_strings=True,
        ),
        nullable=False,
        default=ApprovalWorkflowStatus.DRAFT,
        index=True,
    )
    approval_priority = Column(
        Enum(
            ApprovalWorkflowPriority,
            name="approvalworkflowpriority",
            values_callable=_enum_values,
            validate_strings=True,
        ),
        nullable=False,
        default=ApprovalWorkflowPriority.NORMAL,
        index=True,
    )
    approval_due_at = Column(DateTime(timezone=True), nullable=True, index=True)
    approval_submitted_at = Column(DateTime(timezone=True), nullable=True, index=True)
    approval_submitted_by_user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True, index=True)
    approval_decided_at = Column(DateTime(timezone=True), nullable=True, index=True)
    approval_decided_by_user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True, index=True)
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    # Relationships
    workspace = relationship("Workspace", back_populates="notes")
    owner = relationship(
        "User",
        foreign_keys=[user_id],
        back_populates="owned_notes",
    )
    collaborators = relationship("NoteCollaborator", back_populates="note", cascade="all, delete-orphan")
    invites = relationship("NoteInvite", back_populates="note", cascade="all, delete-orphan")
    comments = relationship("NoteComment", back_populates="note", cascade="all, delete-orphan")
    notifications = relationship("UserNotification", back_populates="note", cascade="all, delete-orphan")
    approval_submitted_by = relationship(
        "User",
        foreign_keys=[approval_submitted_by_user_id],
        back_populates="submitted_note_approvals",
    )
    approval_decided_by = relationship(
        "User",
        foreign_keys=[approval_decided_by_user_id],
        back_populates="decided_note_approvals",
    )
    approval_transitions = relationship(
        "NoteApprovalTransition",
        back_populates="note",
        cascade="all, delete-orphan",
        order_by="NoteApprovalTransition.created_at.desc()",
    )

    # Indexes
    __table_args__ = (
        Index('idx_note_workspace', 'workspace_id', 'created_at'),
        Index('idx_note_user', 'user_id', 'updated_at'),
        Index('idx_note_type', 'note_type'),
        Index('idx_note_approval_dashboard', 'workspace_id', 'approval_status', 'approval_due_at', 'approval_priority'),
        Index('idx_note_approval_submitter', 'approval_submitted_by_user_id', 'approval_status', 'approval_submitted_at'),
    )


class NoteCaptureEvent(Base):
    """Durable note capture contract and idempotency record."""

    __tablename__ = "note_capture_events"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)

    idempotency_key = Column(String(255), nullable=False, unique=True)
    correlation_id = Column(String(255), nullable=False, index=True)
    capture_source = Column(String(100), nullable=False, index=True)
    capture_path = Column(String(100), nullable=False, index=True)

    workspace_id = Column(
        UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    user_id = Column(
        UUID(as_uuid=True),
        ForeignKey("users.id"),
        nullable=False,
        index=True,
    )

    note_id = Column(
        UUID(as_uuid=True),
        ForeignKey("notes.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    title = Column(String(500), nullable=False)
    content_hash = Column(String(64), nullable=False, index=True)

    payload_metadata = Column(
        "metadata",
        JSONB,
        nullable=False,
        default=dict,
        server_default=sa.text("'{}'::jsonb"),
    )

    status = Column(
        String(40),
        nullable=False,
        default="received",
        server_default="received",
        index=True,
    )

    error = Column(Text, nullable=True)

    received_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False, index=True)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False, index=True)

    note = relationship("Note", foreign_keys=[note_id], lazy="selectin")
    workspace = relationship("Workspace", foreign_keys=[workspace_id], lazy="selectin")
    user = relationship("User", foreign_keys=[user_id], lazy="selectin")

    __table_args__ = (
        Index("idx_note_capture_events_workspace_source", "workspace_id", "capture_source", "created_at"),
        Index("idx_note_capture_events_note_status", "note_id", "status", "updated_at"),
    )

class NoteEnrichmentStep(Base):
    """Per-note enrichment step state for retries, failures, and debugging."""

    __tablename__ = "note_enrichment_steps"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)

    note_id = Column(
        UUID(as_uuid=True),
        ForeignKey("notes.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    capture_event_id = Column(
        UUID(as_uuid=True),
        ForeignKey("note_capture_events.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    step = Column(String(80), nullable=False, index=True)

    status = Column(
        String(40),
        nullable=False,
        default="pending",
        server_default="pending",
        index=True,
    )

    attempts = Column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
    )

    correlation_id = Column(String(255), nullable=True, index=True)
    task_id = Column(String(255), nullable=True)
    error = Column(Text, nullable=True)

    result_metadata = Column(
        "metadata",
        JSONB,
        nullable=False,
        default=dict,
        server_default=sa.text("'{}'::jsonb"),
    )

    duration_ms = Column(Integer, nullable=True)

    started_at = Column(DateTime(timezone=True), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    failed_at = Column(DateTime(timezone=True), nullable=True)

    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False, index=True)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False, index=True)

    note = relationship("Note", foreign_keys=[note_id], lazy="joined")
    capture_event = relationship("NoteCaptureEvent", foreign_keys=[capture_event_id], lazy="joined")

    __table_args__ = (
        UniqueConstraint("note_id", "step", name="uq_note_enrichment_steps_note_step"),
        Index("idx_note_enrichment_steps_event_status", "capture_event_id", "status", "updated_at"),
        Index("idx_note_enrichment_steps_note_status", "note_id", "status", "updated_at"),
    )


class NoteCollaborator(Base):
    """Note-scoped collaborator access granted outside of workspace membership."""

    __tablename__ = "note_collaborators"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    note_id = Column(UUID(as_uuid=True), ForeignKey("notes.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    role = Column(
        Enum(
            NoteCollaborationRole,
            name="notecollaborationrole",
            values_callable=_enum_values,
            validate_strings=True,
        ),
        nullable=False,
        default=NoteCollaborationRole.VIEWER,
    )
    granted_by_user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), index=True)

    note = relationship("Note", back_populates="collaborators")
    user = relationship("User", foreign_keys=[user_id], back_populates="note_collaborations")
    granted_by = relationship("User", foreign_keys=[granted_by_user_id], back_populates="granted_note_collaborations")

    __table_args__ = (
        UniqueConstraint("note_id", "user_id", name="uq_note_collaborators_note_user"),
        Index("idx_note_collaborators_note_role", "note_id", "role", "updated_at"),
        Index("idx_note_collaborators_user_role", "user_id", "role", "updated_at"),
    )


class NoteInvite(Base):
    """Secure note collaboration invite persisted until accepted, revoked, or expired."""

    __tablename__ = "note_invites"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    note_id = Column(UUID(as_uuid=True), ForeignKey("notes.id", ondelete="CASCADE"), nullable=False, index=True)
    inviter_user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    invitee_email = Column(String(255), nullable=True, index=True)
    invitee_user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    role = Column(
        Enum(
            NoteCollaborationRole,
            name="notecollaborationrole",
            values_callable=_enum_values,
            validate_strings=True,
        ),
        nullable=False,
        default=NoteCollaborationRole.VIEWER,
    )
    status = Column(
        Enum(
            NoteInviteStatus,
            name="noteinvitestatus",
            values_callable=_enum_values,
            validate_strings=True,
        ),
        nullable=False,
        default=NoteInviteStatus.PENDING,
        index=True,
    )
    token_hash = Column(String(128), nullable=False, unique=True)
    expires_at = Column(DateTime(timezone=True), nullable=False, index=True)
    accepted_at = Column(DateTime(timezone=True), nullable=True)
    revoked_at = Column(DateTime(timezone=True), nullable=True)
    message = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), index=True)

    note = relationship("Note", back_populates="invites")
    inviter = relationship("User", foreign_keys=[inviter_user_id], back_populates="sent_note_invites")
    invitee_user = relationship("User", foreign_keys=[invitee_user_id], back_populates="targeted_note_invites")

    __table_args__ = (
        Index("idx_note_invites_note_status", "note_id", "status", "created_at"),
        Index("idx_note_invites_email_status", "invitee_email", "status", "expires_at"),
        Index("idx_note_invites_user_status", "invitee_user_id", "status", "expires_at"),
    )


class NoteComment(Base):
    """Threaded note discussion comment with nested replies and resolution state."""

    __tablename__ = "note_comments"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    note_id = Column(UUID(as_uuid=True), ForeignKey("notes.id", ondelete="CASCADE"), nullable=False, index=True)
    author_user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True)
    parent_comment_id = Column(UUID(as_uuid=True), ForeignKey("note_comments.id", ondelete="CASCADE"), nullable=True, index=True)
    depth = Column(Integer, nullable=False, default=0)
    body = Column(Text, nullable=False)
    is_resolved = Column(Boolean, nullable=False, default=False, index=True)
    resolved_by_user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True, index=True)
    resolved_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False, index=True)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False, index=True)
    deleted_at = Column(DateTime(timezone=True), nullable=True, index=True)

    note = relationship("Note", back_populates="comments")
    author = relationship("User", foreign_keys=[author_user_id], back_populates="authored_note_comments", lazy="selectin")
    parent_comment = relationship("NoteComment", remote_side=[id], back_populates="replies")
    replies = relationship("NoteComment", back_populates="parent_comment", cascade="all, delete-orphan")
    resolved_by = relationship("User", foreign_keys=[resolved_by_user_id], back_populates="resolved_note_comments", lazy="selectin")
    mentions = relationship("NoteCommentMention", back_populates="comment", cascade="all, delete-orphan")
    reactions = relationship("NoteCommentReaction", back_populates="comment", cascade="all, delete-orphan")
    notifications = relationship("UserNotification", back_populates="comment", cascade="all, delete-orphan")

    __table_args__ = (
        Index("idx_note_comments_note_thread", "note_id", "parent_comment_id", "created_at"),
        Index("idx_note_comments_note_resolved", "note_id", "is_resolved", "updated_at"),
        Index("idx_note_comments_parent_created", "parent_comment_id", "created_at"),
    )


class NoteApprovalTransition(Base):
    """Durable audit-friendly history of note approval workflow state changes."""

    __tablename__ = "note_approval_transitions"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    note_id = Column(UUID(as_uuid=True), ForeignKey("notes.id", ondelete="CASCADE"), nullable=False, index=True)
    workspace_id = Column(UUID(as_uuid=True), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=True, index=True)
    actor_user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    from_status = Column(
        Enum(
            ApprovalWorkflowStatus,
            name="approvalworkflowstatus",
            values_callable=_enum_values,
            validate_strings=True,
        ),
        nullable=False,
    )
    to_status = Column(
        Enum(
            ApprovalWorkflowStatus,
            name="approvalworkflowstatus",
            values_callable=_enum_values,
            validate_strings=True,
        ),
        nullable=False,
        index=True,
    )
    comment = Column(Text, nullable=True)
    due_at_snapshot = Column(DateTime(timezone=True), nullable=True)
    priority_snapshot = Column(
        Enum(
            ApprovalWorkflowPriority,
            name="approvalworkflowpriority",
            values_callable=_enum_values,
            validate_strings=True,
        ),
        nullable=False,
        default=ApprovalWorkflowPriority.NORMAL,
    )
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False, index=True)

    note = relationship("Note", back_populates="approval_transitions")
    actor = relationship("User", foreign_keys=[actor_user_id], back_populates="note_approval_transitions")

    __table_args__ = (
        Index("idx_note_approval_transitions_note_created", "note_id", "created_at"),
        Index("idx_note_approval_transitions_workspace_status", "workspace_id", "to_status", "created_at"),
    )


class NoteCommentMention(Base):
    """Resolved mention links for one comment."""

    __tablename__ = "note_comment_mentions"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    comment_id = Column(UUID(as_uuid=True), ForeignKey("note_comments.id", ondelete="CASCADE"), nullable=False, index=True)
    mentioned_user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True)
    mention_token = Column(String(255), nullable=False)
    start_offset = Column(Integer, nullable=False)
    end_offset = Column(Integer, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False, index=True)

    comment = relationship("NoteComment", back_populates="mentions")
    mentioned_user = relationship("User", foreign_keys=[mentioned_user_id], back_populates="comment_mentions", lazy="selectin")

    __table_args__ = (
        UniqueConstraint("comment_id", "mentioned_user_id", name="uq_note_comment_mentions_comment_user"),
        Index("idx_note_comment_mentions_user_created", "mentioned_user_id", "created_at"),
    )


class NoteCommentReaction(Base):
    """Single reaction instance applied by one user to one comment."""

    __tablename__ = "note_comment_reactions"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    comment_id = Column(UUID(as_uuid=True), ForeignKey("note_comments.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    emoji = Column(
        Enum(
            NoteCommentReactionType,
            name="notecommentreactiontype",
            values_callable=_enum_values,
            validate_strings=True,
        ),
        nullable=False,
        index=True,
    )
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False, index=True)

    comment = relationship("NoteComment", back_populates="reactions")
    user = relationship("User", foreign_keys=[user_id], back_populates="comment_reactions", lazy="selectin")

    __table_args__ = (
        UniqueConstraint("comment_id", "user_id", "emoji", name="uq_note_comment_reactions_comment_user_emoji"),
        Index("idx_note_comment_reactions_comment_emoji", "comment_id", "emoji", "created_at"),
    )


class UserNotification(Base):
    """Durable user notification record for note comment activity."""

    __tablename__ = "user_notifications"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    actor_user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    workspace_id = Column(UUID(as_uuid=True), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=True, index=True)
    note_id = Column(UUID(as_uuid=True), ForeignKey("notes.id", ondelete="CASCADE"), nullable=True, index=True)
    comment_id = Column(UUID(as_uuid=True), ForeignKey("note_comments.id", ondelete="CASCADE"), nullable=True, index=True)
    notification_type = Column(
        Enum(
            UserNotificationType,
            name="usernotificationtype",
            values_callable=_enum_values,
            validate_strings=True,
        ),
        nullable=False,
        index=True,
    )
    payload = Column(JSONB, nullable=False, default=dict)
    is_read = Column(Boolean, nullable=False, default=False, index=True)
    read_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False, index=True)

    user = relationship("User", foreign_keys=[user_id], back_populates="notifications", lazy="selectin")
    actor = relationship("User", foreign_keys=[actor_user_id], back_populates="triggered_notifications", lazy="selectin")
    note = relationship("Note", back_populates="notifications")
    comment = relationship("NoteComment", back_populates="notifications")

    __table_args__ = (
        UniqueConstraint("user_id", "comment_id", "notification_type", name="uq_user_notifications_comment_type"),
        Index("idx_user_notifications_user_read_created", "user_id", "is_read", "created_at"),
        Index("idx_user_notifications_note_created", "note_id", "created_at"),
    )


class ThinkingSession(Base):
    """Persisted Live Thinking Session metadata and current state."""

    __tablename__ = "thinking_sessions"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    workspace_id = Column(UUID(as_uuid=True), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    note_id = Column(UUID(as_uuid=True), ForeignKey("notes.id", ondelete="SET NULL"), nullable=True, index=True)
    room_id = Column(String(255), nullable=False, unique=True, index=True)
    title = Column(String(255), nullable=False)
    prompt_context = Column(Text, nullable=True)
    created_by_user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    host_user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    phase = Column(
        Enum(
            ThinkingSessionPhase,
            name="thinkingsessionphase",
            values_callable=_enum_values,
            validate_strings=True,
        ),
        nullable=False,
        default=ThinkingSessionPhase.WAITING,
        index=True,
    )
    phase_entered_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    waiting_started_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    gathering_started_at = Column(DateTime(timezone=True), nullable=True)
    synthesizing_started_at = Column(DateTime(timezone=True), nullable=True)
    refining_started_at = Column(DateTime(timezone=True), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    active_synthesis_run_id = Column(UUID(as_uuid=True), nullable=True, index=True)
    synthesis_output = Column(Text, nullable=True)
    refined_output = Column(Text, nullable=True)
    final_output = Column(Text, nullable=True)
    last_refined_by_user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False, index=True)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False, index=True)

    workspace = relationship("Workspace", back_populates="thinking_sessions")
    note = relationship("Note", foreign_keys=[note_id], lazy="selectin")
    creator = relationship("User", foreign_keys=[created_by_user_id], lazy="selectin")
    host = relationship("User", foreign_keys=[host_user_id], lazy="selectin")
    last_refined_by = relationship("User", foreign_keys=[last_refined_by_user_id], lazy="selectin")
    participants = relationship("ThinkingSessionParticipant", back_populates="session", cascade="all, delete-orphan")
    contributions = relationship("ThinkingSessionContribution", back_populates="session", cascade="all, delete-orphan")
    synthesis_runs = relationship("ThinkingSessionSynthesisRun", back_populates="session", cascade="all, delete-orphan")

    __table_args__ = (
        Index("idx_thinking_sessions_workspace_phase", "workspace_id", "phase", "updated_at"),
        Index("idx_thinking_sessions_host_phase", "host_user_id", "phase", "updated_at"),
    )


class ThinkingSessionParticipant(Base):
    """Known participant record for session recovery and auditability."""

    __tablename__ = "thinking_session_participants"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    session_id = Column(UUID(as_uuid=True), ForeignKey("thinking_sessions.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    joined_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False, index=True)
    last_seen_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False, index=True)

    session = relationship("ThinkingSession", back_populates="participants")
    user = relationship("User", lazy="selectin")

    __table_args__ = (
        UniqueConstraint("session_id", "user_id", name="uq_thinking_session_participants_session_user"),
        Index("idx_thinking_session_participants_last_seen", "session_id", "last_seen_at"),
    )


class ThinkingSessionContribution(Base):
    """Participant contribution submitted during the gathering phase."""

    __tablename__ = "thinking_session_contributions"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    session_id = Column(UUID(as_uuid=True), ForeignKey("thinking_sessions.id", ondelete="CASCADE"), nullable=False, index=True)
    author_user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    content = Column(Text, nullable=False)
    created_phase = Column(
        Enum(
            ThinkingSessionPhase,
            name="thinkingsessionphase",
            values_callable=_enum_values,
            validate_strings=True,
        ),
        nullable=False,
        default=ThinkingSessionPhase.GATHERING,
    )
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False, index=True)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False, index=True)

    session = relationship("ThinkingSession", back_populates="contributions")
    author = relationship("User", lazy="selectin")
    votes = relationship("ThinkingSessionVote", back_populates="contribution", cascade="all, delete-orphan")

    __table_args__ = (
        Index("idx_thinking_session_contributions_session_created", "session_id", "created_at"),
    )


class ThinkingSessionVote(Base):
    """Single user vote on a contribution with uniqueness per contribution/user."""

    __tablename__ = "thinking_session_votes"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    session_id = Column(UUID(as_uuid=True), ForeignKey("thinking_sessions.id", ondelete="CASCADE"), nullable=False, index=True)
    contribution_id = Column(UUID(as_uuid=True), ForeignKey("thinking_session_contributions.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False, index=True)

    contribution = relationship("ThinkingSessionContribution", back_populates="votes")
    user = relationship("User", lazy="selectin")

    __table_args__ = (
        UniqueConstraint("contribution_id", "user_id", name="uq_thinking_session_votes_contribution_user"),
        Index("idx_thinking_session_votes_session_contribution", "session_id", "contribution_id"),
    )


class ThinkingSessionSynthesisRun(Base):
    """Immutable record of one synthesis attempt and the contribution snapshot it used."""

    __tablename__ = "thinking_session_synthesis_runs"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    session_id = Column(UUID(as_uuid=True), ForeignKey("thinking_sessions.id", ondelete="CASCADE"), nullable=False, index=True)
    triggered_by_user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    status = Column(
        Enum(
            ThinkingSynthesisStatus,
            name="thinkingsynthesisstatus",
            values_callable=_enum_values,
            validate_strings=True,
        ),
        nullable=False,
        default=ThinkingSynthesisStatus.PENDING,
        index=True,
    )
    model = Column(String(100), nullable=False, default="gpt-4o")
    snapshot_payload = Column(JSONB, nullable=False, default=dict)
    facilitation_prompt = Column(Text, nullable=True)
    output_text = Column(Text, nullable=True)
    error_message = Column(Text, nullable=True)
    started_at = Column(DateTime(timezone=True), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    failed_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False, index=True)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False, index=True)

    session = relationship("ThinkingSession", back_populates="synthesis_runs")
    triggered_by = relationship("User", lazy="selectin")

    __table_args__ = (
        Index("idx_thinking_session_synthesis_runs_session_status", "session_id", "status", "created_at"),
    )


class NoteVersion(Base):
    """Immutable note history snapshot with structured diff metadata."""
    __tablename__ = "note_versions"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    note_id = Column(UUID(as_uuid=True), ForeignKey("notes.id", ondelete="CASCADE"), nullable=False, index=True)
    workspace_id = Column(UUID(as_uuid=True), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=True, index=True)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True)

    version_number = Column(Integer, nullable=False)
    change_reason = Column(String(50), nullable=False, default="updated")
    restored_from_version_id = Column(UUID(as_uuid=True), ForeignKey("note_versions.id"), nullable=True)

    title = Column(String(500), nullable=False)
    content = Column(Text, nullable=False)
    summary = Column(Text, nullable=True)
    tags = Column(JSONB, default=list)
    connections = Column(JSONB, default=list)
    note_type = Column(String(50), nullable=False, default="note")
    source_url = Column(String(1000), nullable=True)
    word_count = Column(Integer, default=0)

    diff_segments = Column(JSONB, default=list)
    version_metadata = Column("metadata", JSONB, default=dict)

    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)

    note = relationship("Note", foreign_keys=[note_id], lazy="joined")
    author = relationship("User", foreign_keys=[user_id], lazy="joined")
    restored_from_version = relationship("NoteVersion", remote_side=[id], lazy="joined")

    __table_args__ = (
        UniqueConstraint("note_id", "version_number", name="uq_note_versions_note_version_number"),
        Index("idx_note_versions_note_created", "note_id", "created_at"),
        Index("idx_note_versions_workspace_note", "workspace_id", "note_id", "created_at"),
    )


class NoteConnectionSuggestion(Base):
    """Suggested note-to-note connection derived from similarity."""

    __tablename__ = "note_connection_suggestions"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    workspace_id = Column(UUID(as_uuid=True), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    source_note_id = Column(UUID(as_uuid=True), ForeignKey("notes.id", ondelete="CASCADE"), nullable=False, index=True)
    suggested_note_id = Column(UUID(as_uuid=True), ForeignKey("notes.id", ondelete="CASCADE"), nullable=False, index=True)

    similarity_score = Column(Float, nullable=False)
    reason = Column(Text, nullable=False)
    status = Column(String(20), nullable=False, default="pending", index=True)  # pending | confirmed | dismissed
    suggestion_metadata = Column("metadata", JSONB, default=dict)

    responded_by = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)
    responded_at = Column(DateTime(timezone=True), nullable=True)

    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), index=True)

    source_note = relationship("Note", foreign_keys=[source_note_id], lazy="joined")
    suggested_note = relationship("Note", foreign_keys=[suggested_note_id], lazy="joined")
    responder = relationship("User", foreign_keys=[responded_by], lazy="joined")

    __table_args__ = (
        UniqueConstraint("workspace_id", "source_note_id", "suggested_note_id", name="uq_note_connection_suggestion_pair"),
        Index("idx_note_connection_suggestions_source_status", "source_note_id", "status", "updated_at"),
        Index("idx_note_connection_suggestions_workspace_status", "workspace_id", "status", "created_at"),
    )


class GraphNode(Base):
    """Persisted knowledge-graph node."""

    __tablename__ = "graph_nodes"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    workspace_id = Column(UUID(as_uuid=True), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    node_type = Column(graph_node_type_enum, nullable=False, index=True)
    external_id = Column(String(255), nullable=False)
    label = Column(String(500), nullable=False)
    normalized_label = Column(String(500), nullable=False, index=True)
    weight = Column(Float, nullable=False, default=1.0)
    node_metadata = Column("metadata", JSONB, default=dict)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), index=True)

    __table_args__ = (
        UniqueConstraint("workspace_id", "node_type", "external_id", name="uq_graph_node_workspace_type_external"),
        Index("idx_graph_node_workspace_type", "workspace_id", "node_type"),
        Index("idx_graph_node_workspace_label", "workspace_id", "normalized_label"),
    )


class GraphEdge(Base):
    """Persisted knowledge-graph edge."""

    __tablename__ = "graph_edges"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    workspace_id = Column(UUID(as_uuid=True), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    edge_type = Column(graph_edge_type_enum, nullable=False, index=True)
    source_node_id = Column(UUID(as_uuid=True), ForeignKey("graph_nodes.id", ondelete="CASCADE"), nullable=False, index=True)
    target_node_id = Column(UUID(as_uuid=True), ForeignKey("graph_nodes.id", ondelete="CASCADE"), nullable=False, index=True)
    weight = Column(Float, nullable=False, default=1.0)
    edge_metadata = Column("metadata", JSONB, default=dict)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), index=True)

    __table_args__ = (
        UniqueConstraint(
            "workspace_id",
            "edge_type",
            "source_node_id",
            "target_node_id",
            name="uq_graph_edge_workspace_type_pair",
        ),
        Index("idx_graph_edge_workspace_type", "workspace_id", "edge_type"),
        Index("idx_graph_edge_workspace_source", "workspace_id", "source_node_id"),
        Index("idx_graph_edge_workspace_target", "workspace_id", "target_node_id"),
    )


class GraphCluster(Base):
    """Persisted semantic graph cluster."""

    __tablename__ = "graph_clusters"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    workspace_id = Column(UUID(as_uuid=True), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    cluster_key = Column(String(120), nullable=False)
    label = Column(String(120), nullable=False)
    description = Column(Text, nullable=False)
    importance = Column(Float, nullable=False, default=1.0)
    cluster_metadata = Column("metadata", JSONB, default=dict)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), index=True)

    memberships = relationship("GraphClusterMembership", back_populates="cluster", cascade="all, delete-orphan")

    __table_args__ = (
        UniqueConstraint("workspace_id", "cluster_key", name="uq_graph_cluster_workspace_key"),
        Index("idx_graph_cluster_workspace_updated", "workspace_id", "updated_at"),
    )


class GraphClusterMembership(Base):
    """Maps graph nodes into a persisted semantic cluster."""

    __tablename__ = "graph_cluster_memberships"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    workspace_id = Column(UUID(as_uuid=True), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    cluster_id = Column(UUID(as_uuid=True), ForeignKey("graph_clusters.id", ondelete="CASCADE"), nullable=False, index=True)
    node_id = Column(UUID(as_uuid=True), ForeignKey("graph_nodes.id", ondelete="CASCADE"), nullable=False, index=True)
    membership_score = Column(Float, nullable=False, default=0.0)
    cluster_rank = Column(Integer, nullable=False, default=0)
    membership_metadata = Column("metadata", JSONB, default=dict)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), index=True)

    cluster = relationship("GraphCluster", back_populates="memberships", lazy="joined")
    node = relationship("GraphNode", lazy="joined")

    __table_args__ = (
        UniqueConstraint("workspace_id", "node_id", name="uq_graph_cluster_membership_workspace_node"),
        UniqueConstraint("cluster_id", "node_id", name="uq_graph_cluster_membership_cluster_node"),
        Index("idx_graph_cluster_membership_cluster_rank", "cluster_id", "cluster_rank"),
        Index("idx_graph_cluster_membership_workspace_cluster", "workspace_id", "cluster_id"),
    )


class ChunkWeight(Base):
    """STEP 8: Chunk credibility weights for feedback-based learning."""
    __tablename__ = "chunk_weights"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    chunk_id = Column(String(255), nullable=False, index=True)  # Reference to chunk
    document_id = Column(UUID(as_uuid=True), ForeignKey("documents.id"), nullable=False, index=True)
    workspace_id = Column(UUID(as_uuid=True), ForeignKey("workspaces.id"), nullable=False, index=True)
    
    # Weight tracking
    credibility_score = Column(Float, default=1.0)  # 0.0 to 2.0 multiplier
    positive_feedback_count = Column(Integer, default=0)  # Times marked as correct
    negative_feedback_count = Column(Integer, default=0)  # Times marked as incorrect
    total_uses = Column(Integer, default=0)  # Total times retrieved
    accuracy_rate = Column(Float, default=0.5)  # (positive / (positive + negative))
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at = Column(DateTime(timezone=True), onupdate=func.now(), index=True)
    
    # Indexes
    __table_args__ = (
        UniqueConstraint('workspace_id', 'document_id', 'chunk_id', name='uq_chunk_weight_scope'),
        Index('idx_chunk_weight_workspace', 'workspace_id', 'created_at'),
        Index('idx_chunk_weight_accuracy', 'accuracy_rate'),
    )


class ConflictReport(Base):
    """FEATURE 3: Conflict detection engine - stores identified contradictions in notes."""
    __tablename__ = "conflict_reports"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    workspace_id = Column(UUID(as_uuid=True), ForeignKey("workspaces.id"), nullable=False, index=True)
    
    # Note references
    note_id_a = Column(UUID(as_uuid=True), ForeignKey("notes.id"), nullable=False)
    note_id_b = Column(UUID(as_uuid=True), ForeignKey("notes.id"), nullable=False)
    
    # Conflict classification
    conflict_type = Column(
        String(50), 
        nullable=False,
        comment="Type: factual | opinion | date | numerical"
    )
    
    # Conflict details
    conflict_summary = Column(Text, nullable=False)  # AI-generated explanation
    conflict_quote_a = Column(Text, nullable=True)  # Relevant excerpt from note A
    conflict_quote_b = Column(Text, nullable=True)  # Relevant excerpt from note B
    
    # Scoring
    similarity_score = Column(Float, nullable=False)  # 0.0 to 1.0
    severity = Column(String(50), nullable=False, default="medium")  # low | medium | high
    
    # Resolution tracking
    status = Column(String(50), nullable=False, default="pending")  # pending | resolved | dismissed
    resolution_note = Column(Text, nullable=True)
    resolved_at = Column(DateTime(timezone=True), nullable=True)
    resolved_by = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    
    # Relationships
    note_a = relationship("Note", foreign_keys=[note_id_a], lazy="joined")
    note_b = relationship("Note", foreign_keys=[note_id_b], lazy="joined")
    resolver = relationship("User", lazy="joined", foreign_keys=[resolved_by])
    
    # Indexes
    __table_args__ = (
        UniqueConstraint('note_id_a', 'note_id_b', name='uq_conflict_pair'),
        Index('idx_conflict_workspace_status', 'workspace_id', 'status', 'created_at'),
        Index('idx_conflict_severity', 'severity', 'created_at'),
    )


class SearchQuery(Base):
    """Search query history for analytics and learning."""
    __tablename__ = "search_queries"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    workspace_id = Column(UUID(as_uuid=True), ForeignKey("workspaces.id"), nullable=False, index=True)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True)
    
    # Query details
    query_text = Column(String(2000), nullable=False)
    
    # Query embedding for similarity clustering
    # Stores 1536D OpenAI embeddings as JSON (~20-25KB when serialized)
    query_embedding = Column(Text, nullable=True)  # Changed from String(10000) to Text for larger embeddings
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    
    # Relationships
    workspace = relationship("Workspace")
    user = relationship("User")
    
    # Indexes
    __table_args__ = (
        Index('idx_search_query_workspace', 'workspace_id', 'created_at'),
        Index('idx_search_query_user', 'user_id', 'created_at'),
    )


class SearchLog(Base):
    """Search query execution log with results tracking."""
    __tablename__ = "search_logs"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    workspace_id = Column(UUID(as_uuid=True), ForeignKey("workspaces.id"), nullable=False, index=True)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True)
    
    # Query details
    query_text = Column(String(2000), nullable=False)
    
    # Results
    result_chunk_ids = Column(JSONB, default=list)  # Array of chunk UUIDs returned
    result_count = Column(Integer, default=0)
    result_snapshot = Column(JSONB, default=list)  # Ranked result payloads shown to the user

    # User interaction (updated on click)
    clicked_count = Column(Integer, default=0)
    clicked_chunk_ids = Column(JSONB, default=list)

    # Performance metrics
    search_duration_ms = Column(Integer, nullable=True)
    retrieval_metadata = Column(JSONB, default=dict)
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    
    # Relationships
    workspace = relationship("Workspace")
    user = relationship("User")
    
    # Indexes
    __table_args__ = (
        Index('idx_search_log_workspace', 'workspace_id', 'created_at'),
        Index('idx_search_log_user', 'user_id', 'created_at'),
        Index('idx_search_log_query', 'query_text'),
    )


class SearchFeedbackTargetKind(str, PyEnum):
    """Granularity of feedback captured from semantic search experiences."""

    ANSWER = "answer"
    RESULT = "result"


class SearchFeedback(Base):
    """Typed, context-linked semantic-search feedback."""

    __tablename__ = "search_feedback"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    workspace_id = Column(UUID(as_uuid=True), ForeignKey("workspaces.id"), nullable=False, index=True)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True)
    search_log_id = Column(UUID(as_uuid=True), ForeignKey("search_logs.id"), nullable=True, index=True)
    query_id = Column(UUID(as_uuid=True), ForeignKey("queries.id"), nullable=True, index=True)
    answer_id = Column(UUID(as_uuid=True), ForeignKey("answers.id"), nullable=True, index=True)

    # Uniqueness scope to support safe create/update behavior from repeated submits.
    context_key = Column(String(255), nullable=False)
    scope_key = Column(String(255), nullable=False)

    # Feedback payload
    target_kind = Column(String(20), nullable=False, default=SearchFeedbackTargetKind.ANSWER.value)
    target_result_id = Column(String(255), nullable=True, index=True)
    feedback_type = Column(String(64), nullable=False, index=True)
    rating_value = Column(Integer, nullable=True)
    reason_code = Column(String(64), nullable=True, index=True)
    comment = Column(Text, nullable=True)

    # Search/query context
    query_text = Column(Text, nullable=False)
    query_embedding_provider = Column(String(64), nullable=True)
    query_embedding_model = Column(String(128), nullable=True)
    result_ids = Column(JSONB, default=list)
    result_snapshot = Column(JSONB, default=list)
    answer_snapshot = Column(JSONB, default=dict)
    retrieval_diagnostics = Column(JSONB, default=dict)
    metadata_json = Column(JSONB, default=dict)

    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), index=True)

    workspace = relationship("Workspace")
    user = relationship("User")
    search_log = relationship("SearchLog")
    query = relationship("Query")
    answer = relationship("Answer")

    __table_args__ = (
        UniqueConstraint("workspace_id", "user_id", "context_key", "scope_key", name="uq_search_feedback_user_context_scope"),
        Index("idx_search_feedback_workspace_created", "workspace_id", "created_at"),
        Index("idx_search_feedback_workspace_type", "workspace_id", "feedback_type", "created_at"),
        Index("idx_search_feedback_workspace_reason", "workspace_id", "reason_code", "created_at"),
        Index("idx_search_feedback_workspace_result", "workspace_id", "target_result_id", "created_at"),
    )
