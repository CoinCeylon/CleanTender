# Data model reference — CleanTender

[← Project README](../../README.md)

21 ORM tables and 169 explicitly mapped fields discovered in source. This is not a live PostgreSQL schema dump; use `backend/apply_migrations.py` and inspect actual database metadata. The profile metadata table is managed separately. Protect account, qualification, delivery, secret and operational records; back up storage with the database.

## `account_audit`

Model: `AccountAudit` · Source: `backend/app/models/account_audit.py`.

| Field | Python annotation | Column declaration |
| --- | --- | --- |
| `id` | `Mapped[int]` | `mapped_column(primary_key=True)` |
| `target_id` | `Mapped[int]` | `mapped_column(index=True)` |
| `actor_id` | `Mapped[int \| None]` | `mapped_column(nullable=True)` |
| `action` | `Mapped[str]` | `mapped_column(String(50))` |
| `detail` | `Mapped[str]` | `mapped_column(Text)` |
| `created_at` | `Mapped[datetime]` | `mapped_column(DateTime(timezone=True), server_default=func.now())` |

## `tender_bookmarks`

Model: `TenderBookmark` · Source: `backend/app/models/apex.py`.

| Field | Python annotation | Column declaration |
| --- | --- | --- |
| `user_id` | `Mapped[int]` | `mapped_column(ForeignKey('users.id', ondelete='CASCADE'), primary_key=True)` |
| `tender_id` | `Mapped[int]` | `mapped_column(ForeignKey('tenders.id', ondelete='CASCADE'), primary_key=True)` |
| `created_at` | `Mapped[datetime]` | `mapped_column(DateTime(timezone=True), default=now)` |

## `tender_questions`

Model: `TenderQuestion` · Source: `backend/app/models/apex.py`.

| Field | Python annotation | Column declaration |
| --- | --- | --- |
| `id` | `Mapped[int]` | `mapped_column(primary_key=True)` |
| `tender_id` | `Mapped[int]` | `mapped_column(ForeignKey('tenders.id', ondelete='CASCADE'), index=True)` |
| `author_id` | `Mapped[int]` | `mapped_column(ForeignKey('users.id'))` |
| `question` | `Mapped[str]` | `mapped_column(Text)` |
| `answer` | `Mapped[str \| None]` | `mapped_column(Text, nullable=True)` |
| `created_at` | `Mapped[datetime]` | `mapped_column(DateTime(timezone=True), default=now)` |
| `answered_at` | `Mapped[datetime \| None]` | `mapped_column(DateTime(timezone=True), nullable=True)` |

## `tender_visits`

Model: `TenderVisit` · Source: `backend/app/models/apex.py`.

| Field | Python annotation | Column declaration |
| --- | --- | --- |
| `user_id` | `Mapped[int]` | `mapped_column(ForeignKey('users.id', ondelete='CASCADE'), primary_key=True)` |
| `tender_id` | `Mapped[int]` | `mapped_column(ForeignKey('tenders.id', ondelete='CASCADE'), primary_key=True)` |
| `viewed_at` | `Mapped[datetime]` | `mapped_column(DateTime(timezone=True), default=now)` |

## `bids_index`

Model: `BidIndex` · Source: `backend/app/models/bid_index.py`.

| Field | Python annotation | Column declaration |
| --- | --- | --- |
| `id` | `Mapped[int]` | `mapped_column(primary_key=True)` |
| `tender_id` | `Mapped[int]` | `mapped_column(ForeignKey('tenders.id', ondelete='CASCADE'))` |
| `bidder_key` | `Mapped[str]` | `mapped_column(String(64))` |
| `commitment` | `Mapped[str]` | `mapped_column(String(64))` |
| `revealed_amount` | `Mapped[int \| None]` | `mapped_column(BigInteger, nullable=True)` |
| `placed_at` | `Mapped[datetime]` | `mapped_column(DateTime(timezone=True))` |
| `revealed_at` | `Mapped[datetime \| None]` | `mapped_column(DateTime(timezone=True), nullable=True)` |
| `vendor_id` | `Mapped[int \| None]` | `mapped_column(ForeignKey('users.id'), nullable=True, index=True)` |
| `identity_reveal_verified` | `Mapped[bool]` | `mapped_column(default=False, server_default='false')` |
| `payout_key` | `Mapped[str \| None]` | `mapped_column(String(56), nullable=True)` |

Table-level constraints:
```python
(UniqueConstraint('tender_id', 'bidder_key', name='uq_bids_index_tender_bidder'), Index('ix_bids_index_tender_id', 'tender_id'))
```

## `chain_events`

Model: `ChainEvent` · Source: `backend/app/models/chain_event.py`.

| Field | Python annotation | Column declaration |
| --- | --- | --- |
| `id` | `Mapped[int]` | `mapped_column(primary_key=True)` |
| `chain` | `Mapped[str]` | `mapped_column(String(20))` |
| `tender_id` | `Mapped[int \| None]` | `mapped_column(ForeignKey('tenders.id', ondelete='SET NULL'), nullable=True)` |
| `event_type` | `Mapped[str]` | `mapped_column(String(60))` |
| `tx_hash` | `Mapped[str \| None]` | `mapped_column(String(64), nullable=True)` |
| `payload` | `Mapped[dict[str, Any]]` | `mapped_column(JSONB, default=dict, server_default='{}')` |
| `observed_at` | `Mapped[datetime]` | `mapped_column(DateTime(timezone=True), server_default=func.now())` |

Table-level constraints:
```python
(UniqueConstraint('chain', 'tx_hash', 'event_type', name='uq_chain_events_chain_tx_type'), CheckConstraint("chain IN ('cardano','midnight')", name='ck_chain_events_chain'), Index('ix_chain_events_tender_id', 'tender_id'))
```

## `deliveries`

Model: `Delivery` · Source: `backend/app/models/delivery.py`.

| Field | Python annotation | Column declaration |
| --- | --- | --- |
| `id` | `Mapped[int]` | `mapped_column(primary_key=True)` |
| `milestone_id` | `Mapped[int]` | `mapped_column(ForeignKey('milestones.id', ondelete='CASCADE'), index=True)` |
| `vendor_id` | `Mapped[int]` | `mapped_column(ForeignKey('users.id'))` |
| `summary` | `Mapped[str]` | `mapped_column(Text)` |
| `filename` | `Mapped[str \| None]` | `mapped_column(String(200), nullable=True)` |
| `sha256` | `Mapped[str \| None]` | `mapped_column(String(64), nullable=True)` |
| `content` | `Mapped[bytes \| None]` | `mapped_column(LargeBinary, nullable=True, deferred=True)` |
| `submitted_at` | `Mapped[datetime]` | `mapped_column(DateTime(timezone=True), default=lambda: datetime.now(UTC))` |
| `status` | `Mapped[str]` | `mapped_column(String(20), default='submitted')` |
| `feedback` | `Mapped[str \| None]` | `mapped_column(Text, nullable=True)` |

## `contract_issues`

Model: `ContractIssue` · Source: `backend/app/models/delivery.py`.

| Field | Python annotation | Column declaration |
| --- | --- | --- |
| `id` | `Mapped[int]` | `mapped_column(primary_key=True)` |
| `tender_id` | `Mapped[int]` | `mapped_column(ForeignKey('tenders.id', ondelete='CASCADE'), index=True)` |
| `reporter_id` | `Mapped[int]` | `mapped_column(ForeignKey('users.id'))` |
| `reason` | `Mapped[str]` | `mapped_column(Text)` |
| `status` | `Mapped[str]` | `mapped_column(String(20), default='open')` |
| `formal_dispute` | `Mapped[bool]` | `mapped_column(default=False, server_default='false')` |
| `resolved_at` | `Mapped[datetime \| None]` | `mapped_column(DateTime(timezone=True), nullable=True)` |
| `resolution` | `Mapped[str \| None]` | `mapped_column(Text, nullable=True)` |
| `resolved_by` | `Mapped[int \| None]` | `mapped_column(nullable=True)` |
| `created_at` | `Mapped[datetime]` | `mapped_column(DateTime(timezone=True), default=lambda: datetime.now(UTC))` |

## `documents`

Model: `Document` · Source: `backend/app/models/document.py`.

| Field | Python annotation | Column declaration |
| --- | --- | --- |
| `id` | `Mapped[int]` | `mapped_column(primary_key=True)` |
| `tender_id` | `Mapped[int]` | `mapped_column(ForeignKey('tenders.id', ondelete='CASCADE'))` |
| `filename` | `Mapped[str]` | `mapped_column(String(255))` |
| `content_type` | `Mapped[str]` | `mapped_column(String(100))` |
| `size_bytes` | `Mapped[int]` | `mapped_column(BigInteger)` |
| `sha256` | `Mapped[str]` | `mapped_column(String(64))` |
| `storage_path` | `Mapped[str]` | `mapped_column(String(255), unique=True)` |
| `created_at` | `Mapped[datetime]` | `mapped_column(DateTime(timezone=True), server_default=func.now())` |

Table-level constraints:
```python
(Index('ix_documents_tender_id', 'tender_id'),)
```

## `supplier_qualifications`

Model: `Qualification` · Source: `backend/app/models/integrity.py`.

| Field | Python annotation | Column declaration |
| --- | --- | --- |
| `id` | `Mapped[int]` | `mapped_column(primary_key=True)` |
| `tender_id` | `Mapped[int]` | `mapped_column(ForeignKey('tenders.id', ondelete='CASCADE'), index=True)` |
| `vendor_id` | `Mapped[int]` | `mapped_column(ForeignKey('users.id'))` |
| `declaration` | `Mapped[str]` | `mapped_column(Text)` |
| `conflict_declaration` | `Mapped[str]` | `mapped_column(Text)` |
| `status` | `Mapped[str]` | `mapped_column(String(20), default='pending')` |
| `submitted_at` | `Mapped[datetime]` | `mapped_column(DateTime(timezone=True), default=lambda: datetime.now(UTC))` |
| `reviewed_at` | `Mapped[datetime \| None]` | `mapped_column(DateTime(timezone=True), nullable=True)` |
| `reviewer_id` | `Mapped[int \| None]` | `mapped_column(ForeignKey('users.id'), nullable=True)` |
| `review_note` | `Mapped[str \| None]` | `mapped_column(Text, nullable=True)` |

Table-level constraints:
```python
(UniqueConstraint('tender_id', 'vendor_id', name='uq_supplier_qualification'),)
```

## `midnight_jobs`

Model: `MidnightJob` · Source: `backend/app/models/midnight_job.py`.

| Field | Python annotation | Column declaration |
| --- | --- | --- |
| `id` | `Mapped[int]` | `mapped_column(primary_key=True)` |
| `tender_id` | `Mapped[int]` | `mapped_column(ForeignKey('tenders.id', ondelete='CASCADE'))` |
| `bidder_key` | `Mapped[str]` | `mapped_column(String(64))` |
| `kind` | `Mapped[str]` | `mapped_column(String(10))` |
| `status` | `Mapped[str]` | `mapped_column(String(20), default='pending', server_default='pending')` |
| `payload` | `Mapped[dict[str, Any]]` | `mapped_column(JSONB, default=dict, server_default='{}')` |
| `attempts` | `Mapped[int]` | `mapped_column(default=0, server_default='0')` |
| `last_error` | `Mapped[str \| None]` | `mapped_column(Text, nullable=True)` |
| `next_attempt_at` | `Mapped[datetime]` | `mapped_column(DateTime(timezone=True), server_default=func.now(), default=utcnow)` |
| `created_at` | `Mapped[datetime]` | `mapped_column(DateTime(timezone=True), server_default=func.now(), default=utcnow)` |
| `updated_at` | `Mapped[datetime]` | `mapped_column(DateTime(timezone=True), server_default=func.now(), default=utcnow, onupdate=utcnow)` |

Table-level constraints:
```python
(CheckConstraint("kind IN ('bid','reveal')", name='ck_midnight_jobs_kind'), CheckConstraint("status IN ('pending','running','done','failed')", name='ck_midnight_jobs_status'), Index('ix_midnight_jobs_status_next', 'status', 'next_attempt_at'), Index('ix_midnight_jobs_bidder', 'tender_id', 'bidder_key'))
```

## `milestones`

Model: `Milestone` · Source: `backend/app/models/milestone.py`.

| Field | Python annotation | Column declaration |
| --- | --- | --- |
| `id` | `Mapped[int]` | `mapped_column(primary_key=True)` |
| `tender_id` | `Mapped[int]` | `mapped_column(ForeignKey('tenders.id', ondelete='CASCADE'))` |
| `amount_lovelace` | `Mapped[int]` | `mapped_column(BigInteger)` |
| `status` | `Mapped[str]` | `mapped_column(String(20), default='pending', server_default='pending')` |
| `auditor_approved_at` | `Mapped[datetime \| None]` | `mapped_column(DateTime(timezone=True), nullable=True)` |
| `review_note` | `Mapped[str \| None]` | `mapped_column(Text, nullable=True)` |
| `review_requested_at` | `Mapped[datetime \| None]` | `mapped_column(DateTime(timezone=True), nullable=True)` |
| `approved_at` | `Mapped[datetime \| None]` | `mapped_column(DateTime(timezone=True), nullable=True)` |
| `release_tx` | `Mapped[str \| None]` | `mapped_column(String(64), nullable=True)` |
| `released_at` | `Mapped[datetime \| None]` | `mapped_column(DateTime(timezone=True), nullable=True)` |

Table-level constraints:
```python
(UniqueConstraint('tender_id', 'position', name='uq_milestones_tender_position'), CheckConstraint("status IN ('pending','approved','released')", name='ck_milestones_status'), CheckConstraint('position >= 0', name='ck_milestones_position'), CheckConstraint('amount_lovelace > 0', name='ck_milestones_amount'), Index('ix_milestones_tender_id', 'tender_id'))
```

## `notifications`

Model: `Notification` · Source: `backend/app/models/nexus.py`.

| Field | Python annotation | Column declaration |
| --- | --- | --- |
| `id` | `Mapped[int]` | `mapped_column(primary_key=True)` |
| `user_id` | `Mapped[int]` | `mapped_column(ForeignKey('users.id'), index=True)` |
| `event_key` | `Mapped[str]` | `mapped_column(String(64))` |
| `title` | `Mapped[str]` | `mapped_column(String(150))` |
| `body` | `Mapped[str]` | `mapped_column(Text)` |
| `href` | `Mapped[str]` | `mapped_column(String(240))` |
| `created_at` | `Mapped[datetime]` | `mapped_column(DateTime(timezone=True), default=now)` |
| `read_at` | `Mapped[datetime \| None]` | `mapped_column(DateTime(timezone=True), nullable=True)` |

Table-level constraints:
```python
(UniqueConstraint('user_id', 'event_key', name='uq_notifications_user_event'),)
```

## `business_profiles`

Model: `BusinessProfile` · Source: `backend/app/models/nexus.py`.

| Field | Python annotation | Column declaration |
| --- | --- | --- |
| `user_id` | `Mapped[int]` | `mapped_column(ForeignKey('users.id'), primary_key=True)` |
| `description` | `Mapped[str]` | `mapped_column(Text, default='')` |
| `registration` | `Mapped[str]` | `mapped_column(String(100), default='')` |
| `contact` | `Mapped[str]` | `mapped_column(String(180), default='')` |
| `specialty` | `Mapped[str]` | `mapped_column(String(180), default='')` |
| `website` | `Mapped[str]` | `mapped_column(String(300), default='')` |

## `contract_messages`

Model: `ContractMessage` · Source: `backend/app/models/nexus.py`.

| Field | Python annotation | Column declaration |
| --- | --- | --- |
| `id` | `Mapped[int]` | `mapped_column(primary_key=True)` |
| `tender_id` | `Mapped[int]` | `mapped_column(ForeignKey('tenders.id'), index=True)` |
| `author_id` | `Mapped[int]` | `mapped_column(ForeignKey('users.id'))` |
| `body` | `Mapped[str]` | `mapped_column(Text)` |
| `created_at` | `Mapped[datetime]` | `mapped_column(DateTime(timezone=True), default=now)` |

## `login_limits`

Model: `LoginLimit` · Source: `backend/app/models/nexus.py`.

| Field | Python annotation | Column declaration |
| --- | --- | --- |
| `key` | `Mapped[str]` | `mapped_column(String(64), primary_key=True)` |
| `bucket` | `Mapped[int]` | `mapped_column(Integer, primary_key=True)` |
| `attempts` | `Mapped[int]` | `mapped_column(Integer, default=0)` |

## `delivery_attachments`

Model: `DeliveryAttachment` · Source: `backend/app/models/nexus.py`.

| Field | Python annotation | Column declaration |
| --- | --- | --- |
| `id` | `Mapped[int]` | `mapped_column(primary_key=True)` |
| `delivery_id` | `Mapped[int]` | `mapped_column(ForeignKey('deliveries.id', ondelete='CASCADE'), index=True)` |
| `filename` | `Mapped[str]` | `mapped_column(String(200))` |
| `sha256` | `Mapped[str]` | `mapped_column(String(64))` |
| `size_bytes` | `Mapped[int]` | `mapped_column(Integer)` |
| `content` | `Mapped[bytes]` | `mapped_column(LargeBinary, deferred=True)` |

## `milestone_schedules`

Model: `MilestoneSchedule` · Source: `backend/app/models/nexus.py`.

| Field | Python annotation | Column declaration |
| --- | --- | --- |
| `milestone_id` | `Mapped[int]` | `mapped_column(ForeignKey('milestones.id', ondelete='CASCADE'), primary_key=True)` |
| `due_at` | `Mapped[datetime]` | `mapped_column(DateTime(timezone=True))` |

## `relay_jobs`

Model: `RelayJob` · Source: `backend/app/models/relay_job.py`.

| Field | Python annotation | Column declaration |
| --- | --- | --- |
| `id` | `Mapped[int]` | `mapped_column(primary_key=True)` |
| `tender_id` | `Mapped[int]` | `mapped_column(ForeignKey('tenders.id', ondelete='CASCADE'))` |
| `status` | `Mapped[str]` | `mapped_column(String(20), default='pending', server_default='pending')` |
| `attempts` | `Mapped[int]` | `mapped_column(default=0, server_default='0')` |
| `last_error` | `Mapped[str \| None]` | `mapped_column(Text, nullable=True)` |
| `tx_hash` | `Mapped[str \| None]` | `mapped_column(String(64), nullable=True)` |
| `next_attempt_at` | `Mapped[datetime]` | `mapped_column(DateTime(timezone=True), server_default=func.now(), default=utcnow)` |
| `created_at` | `Mapped[datetime]` | `mapped_column(DateTime(timezone=True), server_default=func.now(), default=utcnow)` |
| `updated_at` | `Mapped[datetime]` | `mapped_column(DateTime(timezone=True), server_default=func.now(), default=utcnow, onupdate=utcnow)` |

Table-level constraints:
```python
(CheckConstraint("status IN ('pending','running','done','failed')", name='ck_relay_jobs_status'), Index('uq_relay_jobs_one_live_per_tender', 'tender_id', unique=True, postgresql_where=text("status <> 'failed'")), Index('ix_relay_jobs_status_next', 'status', 'next_attempt_at'))
```

## `tenders`

Model: `Tender` · Source: `backend/app/models/tender.py`.

| Field | Python annotation | Column declaration |
| --- | --- | --- |
| `id` | `Mapped[int]` | `mapped_column(primary_key=True)` |
| `title` | `Mapped[str]` | `mapped_column(String(200))` |
| `description` | `Mapped[str]` | `mapped_column(Text, default='')` |
| `integrity_policy` | `Mapped[bool]` | `mapped_column(default=False, server_default='false')` |
| `qualification_requirements` | `Mapped[str]` | `mapped_column(Text, default='', server_default='')` |
| `category` | `Mapped[str]` | `mapped_column(String(80), default='general')` |
| `budget_lovelace` | `Mapped[int]` | `mapped_column(BigInteger)` |
| `bidding_end` | `Mapped[datetime]` | `mapped_column(DateTime(timezone=True))` |
| `reveal_end` | `Mapped[datetime]` | `mapped_column(DateTime(timezone=True))` |
| `status` | `Mapped[str]` | `mapped_column(String(20), default='draft')` |
| `escrow_version` | `Mapped[int]` | `mapped_column(default=1, server_default='1')` |
| `escrow_tx` | `Mapped[str \| None]` | `mapped_column(String(64), nullable=True)` |
| `midnight_contract` | `Mapped[str \| None]` | `mapped_column(String(64), nullable=True)` |
| `winner_bidder_key` | `Mapped[str \| None]` | `mapped_column(String(64), nullable=True)` |
| `winning_vendor_id` | `Mapped[int \| None]` | `mapped_column(nullable=True, index=True)` |
| `winner_payout_key` | `Mapped[str \| None]` | `mapped_column(String(56), nullable=True)` |
| `winning_bid` | `Mapped[int \| None]` | `mapped_column(BigInteger, nullable=True)` |
| `created_at` | `Mapped[datetime]` | `mapped_column(DateTime(timezone=True), server_default=func.now(), default=utcnow)` |
| `buyer_key_hash` | `Mapped[str \| None]` | `mapped_column(String(56), nullable=True)` |
| `creator_id` | `Mapped[int \| None]` | `mapped_column(nullable=True)` |
| `assigned_auditor_id` | `Mapped[int \| None]` | `mapped_column(nullable=True, index=True)` |
| `auditor_key_hash` | `Mapped[str \| None]` | `mapped_column(String(56), nullable=True)` |
| `awarded_tx` | `Mapped[str \| None]` | `mapped_column(String(64), nullable=True)` |
| `updated_at` | `Mapped[datetime]` | `mapped_column(DateTime(timezone=True), server_default=func.now(), default=utcnow, onupdate=utcnow)` |

Table-level constraints:
```python
(CheckConstraint("status IN ('draft','open','reveal','awarded','completed','cancelled')", name='ck_tenders_status'), CheckConstraint('reveal_end > bidding_end', name='ck_tenders_reveal_after_bidding'), CheckConstraint('budget_lovelace > 0', name='ck_tenders_budget_positive'), Index('ix_tenders_status', 'status'), Index('ix_tenders_category', 'category'), Index('ix_tenders_bidding_end_open', 'bidding_end', postgresql_where=text("status = 'open'")), Index('ix_tenders_reveal_end_reveal', 'reveal_end', postgresql_where=text("status = 'reveal'")))
```

## `users`

Model: `User` · Source: `backend/app/models/user.py`.

| Field | Python annotation | Column declaration |
| --- | --- | --- |
| `id` | `Mapped[int]` | `mapped_column(primary_key=True)` |
| `email` | `Mapped[str]` | `mapped_column(String(255), unique=True, nullable=False)` |
| `password_hash` | `Mapped[str]` | `mapped_column(String(255), nullable=False)` |
| `full_name` | `Mapped[str]` | `mapped_column(String(255), nullable=False)` |
| `role` | `Mapped[str]` | `mapped_column(String(32), default='buyer', nullable=False)` |
| `organization` | `Mapped[str \| None]` | `mapped_column(String(255), nullable=True)` |
| `wallet_address` | `Mapped[str \| None]` | `mapped_column(String(128), nullable=True)` |
| `is_active` | `Mapped[bool]` | `mapped_column(Boolean, default=True, server_default=true(), nullable=False)` |
| `session_version` | `Mapped[int]` | `mapped_column(default=0, server_default='0', nullable=False)` |
| `last_login_at` | `Mapped[datetime \| None]` | `mapped_column(DateTime(timezone=True), nullable=True)` |
| `created_at` | `Mapped[datetime]` | `mapped_column(DateTime(timezone=True), server_default=func.now(), default=utcnow)` |

Table-level constraints:
```python
(CheckConstraint("role IN ('buyer', 'vendor', 'auditor', 'admin')", name='ck_users_role'), Index('ix_users_email', 'email'))
```
