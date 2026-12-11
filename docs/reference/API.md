# API reference — CleanTender

[← Project README](../../README.md)

97 route declarations discovered in the application source. This static inventory is not a running API test; use `/docs` and `/openapi.json` for actual mounted routes, request schemas, response types and authorization. Local demo routes may be omitted from OpenAPI. Never send administrator keys from browser code. HTTP 202 means queued, not confirmed.

## main

Source: `backend/app/main.py`.

| Method | Path | Handler | Declared status |
| --- | --- | --- | --- |
| `GET` | `/health` | `health` | Default |
| `GET` | `/config/chain` | `chain_config` | Default |
| `GET` | `/ready` | `ready` | Default |

## accounts

Source: `backend/app/routers/accounts.py`.

| Method | Path | Handler | Declared status |
| --- | --- | --- | --- |
| `GET` | `/admin/account-directory` | `directory` | Default |
| `GET` | `/admin/users/{uid}` | `detail` | Default |
| `PATCH` | `/admin/users/{uid}` | `edit` | Default |
| `POST` | `/admin/users/{uid}/reset-password` | `reset_password` | Default |
| `PATCH` | `/auth/me` | `edit_self` | Default |
| `POST` | `/auth/change-password` | `change_password` | Default |
| `POST` | `/auth/logout-all` | `logout_all` | Default |

## admin

Source: `backend/app/routers/admin.py`.

| Method | Path | Handler | Declared status |
| --- | --- | --- | --- |
| `GET` | `/admin/overview` | `get_admin_overview` | Default |
| `POST` | `/admin/tenders/{tender_id}/sync` | `force_sync` | Default |
| `POST` | `/admin/tenders/{tender_id}/relay` | `queue_relay` | 202 |
| `POST` | `/admin/tenders/{tender_id}/midnight-sync` | `force_midnight_sync` | Default |
| `GET` | `/admin/users` | `list_users` | Default |
| `POST` | `/admin/users` | `provision_user` | 201 |
| `GET` | `/admin/audit-queue` | `audit_queue` | Default |

## apex

Source: `backend/app/routers/apex.py`.

| Method | Path | Handler | Declared status |
| --- | --- | --- | --- |
| `GET` | `/public/tender-categories` | `categories` | Default |
| `GET` | `/tenders/{tender_id}/clarifications` | `questions` | Default |
| `GET` | `/tenders/{tender_id}/clarifications/{question_id}` | `question_detail` | Default |
| `POST` | `/tenders/{tender_id}/clarifications` | `ask` | 201 |
| `POST` | `/tenders/{tender_id}/clarifications/{question_id}/answer` | `answer` | Default |
| `GET` | `/my/bookmarks` | `bookmarks` | Default |
| `GET` | `/my/bookmarks/{tender_id}` | `bookmark_state` | Default |
| `PUT` | `/my/bookmarks/{tender_id}` | `save` | Default |
| `DELETE` | `/my/bookmarks/{tender_id}` | `unsave` | Default |

## auth

Source: `backend/app/routers/auth.py`.

| Method | Path | Handler | Declared status |
| --- | --- | --- | --- |
| `POST` | `/auth/register` | `register` | status.HTTP_201_CREATED |
| `POST` | `/auth/login` | `login` | Default |
| `GET` | `/auth/demo-profiles` | `demo_profiles` | Default |
| `POST` | `/auth/demo-login` | `demo_login` | Default |
| `GET` | `/auth/me` | `me` | Default |
| `POST` | `/auth/seed` | `seed` | status.HTTP_200_OK |

## bids

Source: `backend/app/routers/bids.py`.

| Method | Path | Handler | Declared status |
| --- | --- | --- | --- |
| `GET` | `/tenders/{tender_id}/bids` | `list_bids` | Default |
| `GET` | `/tenders/{tender_id}/bid-summary` | `bid_summary` | Default |
| `POST` | `/tenders/{tender_id}/bids` | `submit_bid` | status.HTTP_201_CREATED |
| `POST` | `/tenders/{tender_id}/bids/reveal` | `reveal_bid` | Default |
| `GET` | `/tenders/{tender_id}/bids/{bidder_key}/status` | `bid_status` | Default |

## contracts

Source: `backend/app/routers/contracts.py`.

| Method | Path | Handler | Declared status |
| --- | --- | --- | --- |
| `GET` | `/contracts` | `list_contracts` | Default |
| `GET` | `/contracts/{tid}` | `contract_detail` | Default |
| `GET` | `/my/bid-outcomes` | `outcomes` | Default |
| `POST` | `/contracts/{tid}/milestones/{position}/deliveries` | `submit_delivery` | 201 |
| `GET` | `/contracts/{tid}/deliveries/{did}/download` | `evidence` | Default |
| `POST` | `/contracts/{tid}/milestones/{position}/return` | `return_delivery` | Default |
| `POST` | `/contracts/{tid}/issues` | `report` | 201 |
| `POST` | `/contracts/{tid}/issues/{iid}/resolve` | `resolve` | Default |
| `GET` | `/internal/guide/{role}` | `private_guide` | Default |
| `GET` | `/my/workspace-alerts` | `alerts` | Default |

## documents

Source: `backend/app/routers/documents.py`.

| Method | Path | Handler | Declared status |
| --- | --- | --- | --- |
| `POST` | `/tenders/{tender_id}/documents` | `upload_document` | 201 |
| `GET` | `/tenders/{tender_id}/documents` | `list_documents` | Default |
| `GET` | `/documents/{document_id}/download` | `download_document` | Default |
| `DELETE` | `/documents/{document_id}` | `remove_draft_document` | Default |

## events

Source: `backend/app/routers/events.py`.

| Method | Path | Handler | Declared status |
| --- | --- | --- | --- |
| `GET` | `/tenders/{tender_id}/events` | `list_events` | Default |

## integrity

Source: `backend/app/routers/integrity.py`.

| Method | Path | Handler | Declared status |
| --- | --- | --- | --- |
| `GET` | `/tenders/{tid}/qualifications` | `view` | Default |
| `POST` | `/tenders/{tid}/qualifications` | `declare` | 201 |
| `POST` | `/tenders/{tid}/qualifications/{qid}/review` | `review` | Default |
| `GET` | `/my/qualification-queue` | `queue` | Default |

## milestones

Source: `backend/app/routers/milestones.py`.

| Method | Path | Handler | Declared status |
| --- | --- | --- | --- |
| `GET` | `/tenders/{tender_id}/milestones` | `list_milestones` | Default |
| `POST` | `/tenders/{tender_id}/milestones/{position}/approve` | `approve` | Default |
| `POST` | `/tenders/{tender_id}/milestones/{position}/released` | `released` | Default |
| `POST` | `/tenders/{tender_id}/milestones/{position}/audit` | `audit` | Default |
| `POST` | `/tenders/{tender_id}/milestones/{position}/request-changes` | `request_changes` | Default |
| `POST` | `/tenders/{tender_id}/milestones/{position}/simulate-payment` | `simulate_payment` | Default |

## nexus

Source: `backend/app/routers/nexus.py`.

| Method | Path | Handler | Declared status |
| --- | --- | --- | --- |
| `GET` | `/my/analytics` | `analytics` | Default |
| `GET` | `/my/notifications` | `notifications` | Default |
| `POST` | `/my/notifications/read-all` | `read_all` | Default |
| `POST` | `/my/notifications/{nid}/read` | `read_one` | Default |
| `GET` | `/my/business-profile` | `get_profile` | Default |
| `PUT` | `/my/business-profile` | `save_profile` | Default |
| `GET` | `/contracts/{tid}/messages` | `messages` | Default |
| `POST` | `/contracts/{tid}/messages` | `post_message` | 201 |
| `GET` | `/admin/system-health` | `health` | Default |
| `GET` | `/admin/account-audit` | `audit_history` | Default |
| `GET` | `/contracts/{tid}/attachments/{aid}/download` | `download_attachment` | Default |
| `PUT` | `/contracts/{tid}/milestones/{position}/schedule` | `plan_milestone` | Default |
| `POST` | `/admin/system-health/check-cardano` | `check_cardano` | Default |
| `GET` | `/public/award-summary` | `public_award_summary` | Default |

## tenders

Source: `backend/app/routers/tenders.py`.

| Method | Path | Handler | Declared status |
| --- | --- | --- | --- |
| `POST` | `/tenders` | `create_tender` | 201 |
| `GET` | `/tenders` | `list_tenders` | Default |
| `GET` | `/tenders/{tender_id}` | `get_tender` | Default |
| `PATCH` | `/tenders/{tender_id}` | `patch_tender` | Default |
| `POST` | `/tenders/{tender_id}/publish` | `publish_tender` | Default |
| `POST` | `/tenders/{tender_id}/cancel` | `cancel_tender` | Default |
| `GET` | `/tenders/{tender_id}/auto-open` | `auto_open_status` | Default |
| `POST` | `/tenders/{tender_id}/auto-open` | `auto_open_start` | 202 |
| `GET` | `/tenders/{tender_id}/outcome` | `tender_outcome` | Default |
| `GET` | `/tenders/{tender_id}/actions` | `tender_actions` | Default |
| `POST` | `/tenders/{tender_id}/refund` | `refund_tender` | 202 |
| `POST` | `/tenders/{tender_id}/milestones/{position}/pay` | `pay_milestone` | 202 |

## trust_report

Source: `backend/app/routers/trust_report.py`.

| Method | Path | Handler | Declared status |
| --- | --- | --- | --- |
| `GET` | `/tenders/{tender_id}/trust-report` | `trust_report` | Default |

## workspace

Source: `backend/app/routers/workspace.py`.

| Method | Path | Handler | Declared status |
| --- | --- | --- | --- |
| `GET` | `/my/participation` | `participation` | Default |
| `GET` | `/my/participation/{tid}` | `participation_one` | Default |
| `PUT` | `/my/tender-visits/{tid}` | `record_visit` | Default |
| `DELETE` | `/my/tender-visits` | `clear_visits` | Default |
| `GET` | `/my/clarifications` | `clarification_history` | Default |
| `GET` | `/my/action-centre` | `action_centre` | Default |
| `GET` | `/admin/job-directory` | `job_directory` | Default |
| `GET` | `/my/chain-activity` | `chain_activity` | Default |
