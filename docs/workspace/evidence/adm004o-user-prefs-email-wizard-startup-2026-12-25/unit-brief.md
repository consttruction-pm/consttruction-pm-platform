# ADM-004o — User Preferences: Email, Wizards, Startup (Help §2 "Setting User Preferences")

Branch: `enterprise/adm-004o-user-prefs-email-wizard-startup`, cut from fresh main `2fe1a78e4` (the ADM-004n landing).

## The three open rows this unit is scored on

`docs/qa/tools/v26-help-parity-audit/help-topic-verdicts.tsv`, 192 scored rows:

| row | title | page | today | what the booked cell must show |
|---|---|---|---|---|
| 113 | Enter email settings | p.111 | GAP | an Email tab whose protocol / profile / SMTP host / security / port / sender / return address are stored and read back |
| 114 | Set wizard options | p.111 | GAP | Assistance tab with `Use New Activity Wizard` / `Use New Resource Wizard` that actually change how a row is created |
| 116 | Set startup options | p.113 | GAP | Application tab with a Startup Window choice plus the two at-startup dialogs, affecting a real boot |

Row 115 ("Change my password") is already MATCH through `apps/web/src/account-password.ts`, so the password half of
Help's email steps has an existing home and is not this unit's claim.

## Normative text (docs/reference/help/user-guide-v26/pages.txt)

- 2223 `Enter email settings` — Edit > User Preferences, email tab: mail protocol, profile name, password
  (button), Outgoing Mail Server (SMTP), Security list, SMTP port, optional User Name (+password), optional
  User Email Address for returns.
- 2254 `Set wizard options` — Assistance tab: `Use New Resource Wizard`, `Use New Activity Wizard`.
- 2330 `Set startup options` — Application tab: Startup Window selection, `Show the Issue Navigator Dialog at
  Startup`, `Show the Welcome Dialog at Startup`.

## Boundaries that are not negotiable

1. **No secret ever lands in a stored preference, a log, or an artifact.** Help asks for password buttons; CUBI
   keeps that half in the account-password surface (row 115) and this unit stores only non-secret mail routing
   fields. The harness must prove the password fields are absent from the payload, not merely empty.
2. The witness rule from ADM-004n carries over: a served walk certifies the tree under `apps/web/` it booted; any
   rebase, or any main move inside `apps/web/src` + `src/construction_pm` + the harness, voids the certificate and
   forces a fresh Actions witness.
3. No head sha and no run-dependent tally in a tracked comment under `apps/web/`; those live in the artifacts and in
   `marks-census.log`.
4. Scratch stays in `D:/Temp/adm004o`; nothing half-finished is pushed; the three pre-existing stashes belong to
   other lines.
5. Disk: D: had 16.49 GiB free at unit start (threshold 15, target ~17), C: 27.09 GiB — transcripts stay small.

## Open questions the discovery pass must answer

- Is there a user-tier (per-account) preference store, or must one be added under `src/construction_pm`?
- Where is the Edit menu built, and does a Preferences item already exist?
- What gates activity/resource creation today, and is there any dialog framework a wizard can hang on?
- Where does boot choose the window, and what dialog surface can serve as Welcome / Issue Navigator?
