# Relay world fact sheet (source of truth)

Relay is a fictional B2B SaaS: team chat plus project tasks. Made by Relay Labs Inc. This sheet is the single source of truth for the synthetic help center, tickets and eval questions. Any number below must be quoted exactly the same everywhere.

## Basics
- Domains: app at `<slug>.relayapp.com`, help center help.relayapp.com, status page status.relayapp.com, API `https://api.relayapp.com/v2`. Support email: support@relayapp.com. Billing email: billing@relayapp.com. Security reports: security@relayapp.com. Official notification sender: notifications@mail.relayapp.com. Relay never asks for passwords by email or chat.
- Clients: web app (Chrome, Edge, Firefox, Safari: latest 2 versions), desktop app (Windows 10/11, macOS 12+; current version 6.2.1), iOS app (iOS 16+; current 5.8.1), Android app (Android 9+; current 5.8.1). There is no other desktop platform.
- Support hours: Free and Team: email only, Monday to Friday, replies within 3 business days (Free) / 1 business day (Team). Business: priority email and live chat, first response within 4 hours, Monday to Friday 08:00-20:00 UTC. Enterprise: 24/7, first response within 1 hour for severity 1, named Customer Success Manager.
- Navigation: click the workspace name (top left) > "Settings & admin". Admin pages (left menu): Overview, Members, Billing, Security, Data, Audit log, Integrations. Personal settings: click avatar (bottom left) > "Preferences" (tabs: Profile, Notifications, Account security, Appearance, Advanced).

## Plans and prices (USD, per member per month)
| | Free | Team | Business | Enterprise |
|---|---|---|---|---|
| Monthly billing | $0 | $8 | $15 | custom (list price from $22) |
| Annual billing (per month, billed yearly) | $0 | $6.40 (20% off, $76.80/yr) | $12 (20% off, $144/yr) | annual contract only, minimum 100 seats |
| Max members | 15 | 250 | 1,000 | unlimited |
| Searchable message history | last 90 days | unlimited | unlimited | unlimited |
| Storage | 5 GB per workspace | 20 GB per member (pooled) | 50 GB per member (pooled) | 100 GB per member (pooled) |
| Max file size | 25 MB | 250 MB | 2 GB | 5 GB |
| Private channels | up to 3 | unlimited | unlimited | unlimited |
| Integrations | up to 5 | unlimited | unlimited | unlimited |
| Huddles (voice/video) | 1:1 only, 40 minutes max | up to 15 people, screen share | up to 50 people, recording | up to 100 people, recording |
| Task projects | up to 3 | unlimited | unlimited | unlimited |
| Automation runs per month (workspace) | none | 1,000 | 10,000 | 100,000 |
| Guests (no seat charge) | none | up to 10 single-channel guests | up to 100 guests, each in up to 5 channels | unlimited |
| Owners | 1 | 1 | up to 3 | up to 5 |
| SAML SSO | no | no | yes | yes |
| SCIM provisioning | no | no | no | yes |
| Enforce two-factor for all members | no | no | yes | yes |
| Audit log | no | no | yes, kept 1 year | yes, kept 7 years |
| IP allowlist | no | no | no | yes |
| Custom message retention | no | no | yes (30 days to 7 years, workspace-wide) | yes, plus per-channel rules and legal hold |
| Full data export | own data only | public channels | public channels + private channels | everything including DMs |
| Data residency choice (US or EU) | no | no | no | yes |
| Uptime SLA | none | 99.5% | 99.9% | 99.99% |
| Custom fields on tasks | no | no | up to 20 per project | up to 50 per project |
- 14-day free trial of Business for every new workspace, no credit card needed. When it ends the workspace moves to Free unless a plan is chosen.
- Currencies: USD, EUR, GBP. Payment methods: Visa, Mastercard, American Express. ACH debit (US only) for annual Business plans. Invoice/purchase-order payment (net 30) for Enterprise, and for annual Business with 50 or more seats.
- Message length limit 10,000 characters. Pinned items: 50 per channel.

## Billing rules
- Billing pages: Settings & admin > Billing (tabs Plan, Payment method, Invoices, Billing details). Only Owners and Billing Admins can see them.
- Upgrade: takes effect immediately; the difference is charged prorated by day for the rest of the cycle.
- Downgrade (e.g. Business to Team): takes effect at the end of the current billing period, no partial refund. Features lost on the effective date: see downgrade rules.
- Switching between monthly and annual: monthly to annual immediately (prorated credit applied); annual to monthly only at renewal.
- Cancel subscription: Billing > Plan > "Cancel subscription". Paid access continues until the end of the paid period, then the workspace moves to Free. Cancel button is not available on Enterprise (contact the account manager).
- Downgrade to Free effects: messages older than 90 days become hidden (not deleted) and are kept for 60 days; upgrading again within 60 days restores them, after 60 days they are permanently deleted. Storage above 5 GB: nothing is deleted but uploads are blocked until usage is under 5 GB. More than 15 members: Owner has 14 days to choose which 15 stay active; otherwise the 15 most recently active stay active and the rest are deactivated (not deleted). Private channels beyond 3 become read-only archived. Integrations beyond 5: the oldest 5 stay, the rest are paused. Automations pause.
- Seats: adding members mid-cycle is prorated by day. Removing members lowers the seat count at next renewal; there is no credit for the current cycle. Guests and deactivated members do not use seats.
- Refunds: annual plans refundable in full within 14 days of the first purchase or a renewal; monthly plans are not refundable, except duplicate charges which are refunded in full within 5 business days. Refunds go back to the original payment method in 5 to 10 business days.
- Failed payments: automatic retries 1, 3 and 5 days after the first failure. A red banner is shown to Owners and Billing Admins. If unpaid 7 days after the first failure, the workspace becomes read-only. At 30 days it moves to Free. Error code RLY-BILL-402 = card declined.
- Invoices: Billing > Invoices; PDF per payment; available for 7 years. Add a VAT/tax ID and company address under Billing details; it applies to future invoices only. Receipts are emailed to the billing contact within 1 hour of payment.
- Taxes: sales tax / VAT added where required based on billing address.
- Price changes: announced 60 days ahead for existing subscribers; annual subscribers keep the price until renewal.

## Account rules
- Change email: Preferences > Account security > Email > Change. Link sent to the NEW address, valid 24 hours. SSO-managed accounts cannot change email themselves.
- Password: at least 10 characters. Reset link valid 60 minutes, sent from notifications@mail.relayapp.com. After 10 failed sign-in attempts the account is locked for 15 minutes (error RLY-AUTH-423).
- Two-factor: authenticator app (TOTP) or security key (WebAuthn/FIDO2). 10 single-use backup codes. SMS is not supported. Set up at Preferences > Account security > Two-factor authentication. Lost device: use a backup code, otherwise a workspace Owner/Admin can reset 2FA for the member; for personal Free accounts, contact support with identity verification (reply within 3 business days).
- Delete account: Preferences > Account security > Delete account. Must first transfer any workspace you own. 30-day grace period (log in to cancel); after that the profile is erased and messages show "Deleted user".
- Profile photo up to 5 MB (PNG/JPG). Status text up to 100 characters. One login can belong to many workspaces; switch with the workspace rail on the left or Ctrl/Cmd + 1-9.
- Session length: web 30 days (Business and Enterprise admins can set 1 hour to 90 days at Security > Sessions), mobile 90 days. Session expired error RLY-AUTH-401.

## Workspace admin
- Roles: Owner, Admin, Billing Admin, Member, Guest. Owners can do everything incl. delete workspace and manage billing. Admins manage members, channels, integrations but not billing or ownership. Billing Admin sees only billing. Members chat and create tasks. Guests see only invited channels and no member directory.
- Invites: email invites expire after 14 days; shareable invite link (Admin > Members > Invite link) valid 7 days and max 100 uses, can be restricted to a verified email domain. Guest invites expire after 7 days. Default channels: #general and #announcements.
- Workspace URL (slug): 3-30 characters, lowercase letters, numbers and hyphens. Can be changed once every 30 days; the old URL redirects for 90 days.
- Deactivate member: Admin > Members > member menu > Deactivate; frees the seat at next renewal; messages stay.
- Audit log: Admin > Audit log (Business+). Logs sign-ins, role changes, setting changes, exports, integration installs. Filter by actor/date; export CSV up to 100,000 rows.
- Data export: Admin > Data > Export. Owners/Admins only. Format: JSON plus attachments in a ZIP. Download link emailed and valid for 7 days. Export takes up to 24 hours for workspaces over 10 GB.
- Workspace deletion: Owner only, Admin > Overview > Delete workspace. Scheduled 14 days (cancel within window), then production data purged within 30 days, backups within a further 35 days.
- Retention: paid workspaces keep messages forever by default. Business and up can set workspace-wide retention at Admin > Data > Retention (30 days to 7 years). Deleted messages are purged from backups within 35 days. Backups are daily and kept 35 days.

## Security and SSO
- Encryption: TLS 1.2+ in transit, AES-256 at rest. SOC 2 Type II (audited annually), ISO 27001 certified, GDPR compliant with a DPA available. Penetration test yearly by an independent firm; bug bounty at security@relayapp.com. Backup RPO 1 hour, RTO 4 hours.
- SAML SSO (Business+): Admin > Security > Single sign-on. Works with Okta, Microsoft Entra ID, Google Workspace, OneLogin. ACS URL `https://auth.relayapp.com/saml/acs/<workspace-id>`; Entity ID `urn:relay:<workspace-slug>`; NameID must be the user's email. The email domain must be verified first with a DNS TXT record (`relay-verify=<token>`), propagation up to 48 hours (error RLY-SSO-1007 if not verified). Clock skew over 5 minutes fails (RLY-SSO-1002). "Require SSO" can be enforced after a successful test; Owners keep a break-glass password login.
- SCIM (Enterprise): Admin > Security > Provisioning. SCIM token valid 365 days. Create/update/deactivate changes are applied within 5 minutes. Supported attributes: userName (email), name, active, groups mapped to channels.
- IP allowlist (Enterprise): Admin > Security > IP allowlist, up to 100 CIDR ranges. Blocked users see error RLY-AUTH-403. Owners must add their own IP first.
- Session management: members can sign out of other devices at Preferences > Account security > Active sessions; admins can force sign-out of all members.

## Integrations
- GitHub (all plans): links pull requests to tasks via task keys like RLY-142; Settings & admin > Integrations > GitHub > Connect; needs GitHub org owner approval. Task key prefix is the project key (2-5 uppercase letters).
- Google Calendar (Team+): syncs task due dates and sets status to "In a huddle/meeting"; per-member connect at Preferences > Advanced > Calendar.
- Slack import (Team+): Admin > Data > Import. Upload the Slack export ZIP (up to 10 GB). Public channels on Team; private channels and DMs on Business+. Imported messages keep timestamps; users are matched by email.
- Zapier (Team+): triggers New Message, New Task, Task Completed; actions Send Message, Create Task.
- Incoming webhooks (all plans): Channel settings > Integrations > Incoming webhook. Max 1 message per second per webhook; payload text up to 4,000 characters.
- Jira (Business+): two-way sync of status and assignee; Integrations > Jira; project mapping required.

## Tasks
- Create: press `T` anywhere or "+ New task" in a project. Fields: title, assignee, due date, priority (Low, Medium, High, Urgent), labels, description. Subtasks nest 2 levels. Task key format `KEY-number`.
- Views: List, Board (all plans); Timeline and Calendar (Team+). Timeline only shows tasks with a start date and a due date.
- Dependencies (Team+): "Blocked by" / "Blocking"; completing a blocker notifies the assignee.
- Recurring tasks: Daily, Weekly, Monthly, Yearly, or Custom. A new copy is created when the previous is completed (default) or on a fixed schedule; up to 12 future instances are previewed.
- Automations (Team+): Project > Automations > New rule. Trigger + condition + action. Run limits per plan above. Rules that exceed the limit pause and the Owner is emailed at 80% usage.
- CSV import: Project > ... > Import CSV. Max 5,000 rows and 10 MB per file. Required column Title; optional Assignee (email), Due date (YYYY-MM-DD), Priority, Labels.
- Done tasks can be archived; archived tasks remain searchable and can be restored.

## Messaging
- Threads: hover a message > "Reply in thread". Notifications for threads you replied to or follow.
- Search: Cmd/Ctrl+K opens quick switcher; Cmd/Ctrl+F searches the channel; global search bar supports `from:@name`, `in:#channel`, `has:file`, `before:YYYY-MM-DD`, `after:YYYY-MM-DD`.
- Edit own messages any time (shows "edited"); delete own messages any time; Admins can delete others' messages if "Admins can delete any message" is on (Admin > Overview > Messaging).
- File sharing: per-file limits by plan (see table); error RLY-FILE-413 (too large), RLY-FILE-507 (storage full). Image previews for PNG/JPG/GIF/WebP; PDF preview up to 50 pages.
- Huddles: click the headphones icon in a channel/DM. Captions available on Business+. Recording (Business+) is stored for 90 days then deleted, only Owners/Admins and the host can download.
- Notifications: Preferences > Notifications. Default Do Not Disturb schedule 22:00-08:00 local time; "Notify me about" All messages / Mentions & DMs / Nothing per channel; email digest sent if unread for 15 minutes.

## Mobile
- iOS 16+, Android 9+. Offline mode: the last 7 days of messages (up to 500 per channel) are cached; outgoing messages are queued for up to 24 hours. Tasks are read-only offline.
- Push troubleshooting: check Preferences > Notifications > Mobile push is on; Android: set battery to "Unrestricted" for Relay; iOS: allow notifications and check Focus modes. Sign out/in to refresh the push token.
- App lock: Face ID / Touch ID / fingerprint under Preferences > Advanced > App lock; locks after 1 minute by default.
- Uploads from mobile follow plan limits.

## API
- Base URL `https://api.relayapp.com/v2`. Auth: `Authorization: Bearer <token>`. Personal access tokens (prefix `rly_pat_`) created at Preferences > Advanced > API tokens; default expiry 90 days, max 365 days; shown only once. OAuth 2.0 authorization-code flow for apps. Scopes: messages:read, messages:write, tasks:read, tasks:write, admin:read.
- Rate limits per token per minute: Free 60, Team 300, Business 1,200, Enterprise 6,000. Exceeding returns HTTP 429 with code RLY-RATE-429 and `Retry-After` seconds. Headers: `X-RateLimit-Limit`, `X-RateLimit-Remaining`, `X-RateLimit-Reset`.
- Errors JSON: `{"error": {"code": "...", "message": "...", "request_id": "..."}}`. Include request_id when contacting support.
- Pagination: cursor-based, `limit` default 25 max 100, `next_cursor`.
- Idempotency: send `Idempotency-Key` header on POST; keys remembered 24 hours.
- Webhooks (outgoing events): message.created, task.created, task.completed, member.joined. Signed with `X-Relay-Signature` (HMAC-SHA256 of raw body with the signing secret). Receiver must reply 2xx within 10 seconds. Retries 5 times at 1 minute, 5 minutes, 30 minutes, 2 hours, 12 hours; endpoint auto-disabled after 50 consecutive failures.

## Error code catalog
RLY-AUTH-401 session expired; RLY-AUTH-403 IP not allowed; RLY-AUTH-423 account locked; RLY-SSO-1002 SAML clock skew; RLY-SSO-1007 domain not verified; RLY-BILL-402 payment declined; RLY-BILL-409 seat count lower than active members; RLY-FILE-413 file too large; RLY-FILE-507 storage full; RLY-SYNC-503 sync service unavailable (retry in a minute; check status page); RLY-RATE-429 rate limited; RLY-WS-404 workspace URL not found.

## Troubleshooting basics
- Can't sign in: check workspace URL, reset password, 15-minute lock, SSO vs password, browser cookies. Desktop: Help > Clear cache and restart. Slow performance: close unused huddles, desktop app update, disable heavy extensions, workspaces with more than 10,000 channels load slower. Sync issues: RLY-SYNC-503, check status.relayapp.com, hard reload (Ctrl/Cmd+Shift+R).

## Article plan (slugs; id = category/slug)
getting-started: welcome-to-relay, create-a-workspace, invite-teammates, channels-and-dms, plans-overview, keyboard-shortcuts
account: update-your-profile, change-your-email, reset-your-password, set-up-two-factor, delete-your-account, switch-between-workspaces
billing: change-plan, cancel-subscription, downgrade-effects, invoices-and-receipts, update-payment-method, seats-and-proration, refund-policy, failed-payments, free-trial
workspace-admin: roles-and-permissions, manage-members, guest-access, export-workspace-data, audit-log, rename-workspace-url, message-retention-settings, delete-a-workspace
security-sso: saml-sso-setup, scim-provisioning, session-management, ip-allowlist, enforce-two-factor
integrations: github-integration, google-calendar, slack-import, zapier, incoming-webhooks, jira-integration
tasks: create-tasks, recurring-tasks, task-views, task-dependencies, automations, import-tasks-csv
messaging: threads, search-messages, file-sharing-limits, huddles, notification-settings, edit-and-delete-messages
mobile: ios-app, android-app, push-notifications-not-working, offline-mode
troubleshooting: cant-sign-in, error-code-reference, sync-problems, slow-performance
api: api-authentication, rate-limits, outgoing-webhooks, api-errors-and-pagination
That is 60 articles. PDFs (not in articles folder; doc ids `pdf/<name>`): security-whitepaper, data-retention-policy, service-level-agreement.
Near-duplicate clusters on purpose: change-plan / cancel-subscription / downgrade-effects / refund-policy / seats-and-proration; reset-your-password / cant-sign-in / set-up-two-factor; export-workspace-data / delete-a-workspace / message-retention-settings; incoming-webhooks / outgoing-webhooks; roles-and-permissions / guest-access / manage-members.

## SLA (PDF content)
- Uptime commitments monthly: Team 99.5%, Business 99.9%, Enterprise 99.99%. Credits if missed: below commitment but >= 99.0%: 10% of monthly fee; below 99.0% but >= 95.0%: 25%; below 95.0%: 50%. Claim within 30 days of month end by emailing billing@relayapp.com with dates. Excludes scheduled maintenance (announced 72 hours ahead, max 4 hours/month), customer-caused issues, force majeure. Severity levels: Sev 1 (workspace down) 1 hour, Sev 2 (major feature broken) 4 hours, Sev 3 (minor) 1 business day; Enterprise 24/7 for Sev1/2.

## Ticket-only knowledge (appears ONLY in the tickets, never in articles/PDFs)
Each is in the ticket with the ID given (T-1001..T-1025), stated by the agent in the thread or resolution:
- T-1001 Android 5.7.2 on Android 14: push stops after phone update. Fix: in Relay Android Preferences > Advanced turn "Background sync" off then on; fixed in 5.8.0.
- T-1002 Desktop 6.2.0 on Windows: white screen after updating. Fix: delete the folder %APPDATA%\Relay\GPUCache and restart; fixed in 6.2.1.
- T-1003 Entra ID SAML login loops. Cause: NameID format set to "Persistent". Fix: set NameID format to "emailAddress".
- T-1004 Zapier trigger "New Task" silently stops after about 30 days (known issue RLY-4410). Fix: reconnect the Relay account in Zapier (Connections > Reconnect).
- T-1005 CSV import fails silently when dates are DD/MM/YYYY. Fix: use YYYY-MM-DD; also the file must be UTF-8.
- T-1006 Google Calendar duplicates events when workspace time zone differs from calendar time zone. Workaround: set both to the same zone; fixed in server release 2026.09.
- T-1007 Invoice shows wrong VAT after changing billing country. Billing can reissue; reply with the invoice number; reissued within 2 business days (old one voided).
- T-1008 Emoji reactions not showing in Safari 16.0. Fix: update to Safari 16.4 or newer.
- T-1009 Huddle audio echo with Bluetooth headsets on macOS. Fix: in huddle settings set Microphone to the headset (not "Default"), and turn off "Echo cancellation boost".
- T-1010 Uploads of files over 1 GB stuck at 99% over corporate VPN. Workaround: use the desktop app or turn off VPN split-tunnel inspection; server fix rolled out 2026-08-20.
- T-1011 Slack import skips messages whose attachments are over 100 MB (message text is imported, a placeholder "[file too large]" appears).
- T-1012 Outgoing webhook signature mismatch because the receiver re-serialised JSON. Fix: compute the HMAC over the raw request body bytes.
- T-1013 Search misses recent messages for up to 15 minutes after a bulk import (reindexing lag).
- T-1014 iOS 5.8.0 crashes on launch on iOS 16.0. Fix: update iOS to 16.1+ or install app 5.8.1.
- T-1015 After changing workspace URL the GitHub integration stops posting. Fix: disconnect and reconnect GitHub.
- T-1016 Deactivated members still appear in @-mention autocomplete for 24 hours.
- T-1017 Notification emails land in spam in Microsoft 365. Fix: add notifications@mail.relayapp.com to the tenant's safe senders / allow list.
- T-1018 API 429 despite low usage: limit is also applied per IP for tokens created on Free; shared NAT/office IP. Fix: use separate tokens or upgrade (Team and up are per token only).
- T-1019 SCIM creates duplicate users when userName casing differs. Fix: send userName in lowercase.
- T-1020 Nonprofit and education discount: 30% off Team/Business annual plans for verified nonprofits and schools; apply by replying to billing with proof; cannot be applied in the UI; applies from next invoice.
- T-1021 Automation "Move task when PR merged" only fires if the task key is in the PR title, not just the branch name.
- T-1022 Android 5.7.x dark theme flickers. Fix: Preferences > Appearance > Theme set manually to Dark instead of "System".
- T-1023 Timeline view hides tasks lacking a start date (agent says the Timeline docs say nothing; tell customer to set start date, bulk edit via List view select-all > Set start date).
- T-1024 Deleted channels can be restored by support within 30 days (not self-serve); need channel name, approximate deletion date and Owner email.
- T-1025 Ownership transfer when the owner left and is unreachable: support requires domain verification plus a 7-day notice email to the old owner; if no reply, ownership is transferred after day 7.

## Deliberately NOT covered anywhere (use for unanswerable questions; docs must not mention these)
Linux desktop app, Apple Watch / wearable apps, HIPAA or BAA, SOC 1, FedRAMP, China data residency, custom emoji limits, scheduled messages / send later, voice message transcription, AI summaries/assistant features, white-labeling, on-prem/self-hosted version, SMS 2FA, bulk message import from Microsoft Teams, public status of the CEO or company founding/funding/stock, phone support number, desktop app system tray settings, translation of messages, sticker packs, Zoom integration, Salesforce integration, Trello integration, Asana import, time tracking, gantt export to PDF, DPO name, number of customers, mobile tablet layout, custom domain for workspace (e.g. chat.company.com), message reminders ("remind me"), per-channel retention for Business, referral program.
