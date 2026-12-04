# 11 — Decision log

Each decision lists rationale, evidence and approval status. **Approved** means it comes
from the brand source of truth or the mission specification. **Proposed** means it is a
design-system proposal awaiting the brand owner. **Open** means a product/brand decision is
required and was not invented.

| ID | Decision | Rationale | Evidence | Status |
|---|---|---|---|---|
| D-01 | Keep registered anchors `#0F2747`, `#1976D2`, `#F28C28`, `#B8BDC5` and derive a semantic layer beneath them | Anchors already exist in production and are brand-approved; mission forbids replacing them | `apps/web/styles.css`, `CUBI_BRAND.md` | Approved source / derived values proposed |
| D-02 | Do not use the cartoon assistant avatar for CUBI AI; use a geometric C mark | Mission forbids mascots and generic chatbot personas; the existing asset is a cartoon character | `cubi-assistant-avatar.svg`; mission §6.6 | Proposed; retirement of the asset is open |
| D-03 | Display the canonical logo on a white plate in dark theme | The only authorised asset is a white-matted JPEG-in-SVG; inventing a transparent/on-dark variant would violate brand rules | `cubi-platform-logo-primary.svg`, `CUBI_BRAND.md` | Open (needs authorised variant) |
| D-04 | Show Gregorian schedule dates in both languages, with locale digits; do not show Jalali | Schedule parity matters; no approved calendar-display policy exists | Prototype FA screenshots | Open (product decision) |
| D-05 | Gantt timeline remains LTR chronological in RTL; table mirrors | Reading time backwards would be unsafe for engineering; matches current scheduling conventions | `03-engineering-split-fa-dark.png` | Proposed |
| D-06 | Two complete base themes plus context accents; retire arbitrary theme proliferation | Six skins fragment components; context accents preserve environment identity without a second component language | `workspace-theme.ts` audit | Proposed |
| D-07 | Keep or retire the six existing workspace skins | Product decision about user preference vs system coherence | `workspace-theme.ts` | Open |
| D-08 | Copper is an Enterprise/executive accent, not a warning or general action colour | Approved brand guidance; warning has a separate semantic token | Mission §4, tokens | Approved guidance / implementation proposed |
| D-09 | Status text and status solid fills are separate tokens | White on salmon fails contrast; semantic text colours are not automatically safe as fills | Contrast matrix | Proposed |
| D-10 | Compact density uses a 29px row with a 12.5px data floor | Professional density without inaccessible text; mission forbids tiny text | Table screenshots | Proposed |
| D-11 | Mobile activity browsing uses cards, not a 13-column table | The table becomes unusable at 430px; cards preserve review tasks | `15-mobile-engineering-fa-dark.png` | Proposed |
| D-12 | No drag-reschedule, relationship editing or resource levelling in the prototype; Gantt bars focusable but no arrow navigation | Mission forbids scheduling behaviour changes; prototype scope is demonstration | Prototype implementation | Approved boundary / enhancement open |
| D-13 | Scenario arithmetic is working-day addition on fixed assumptions, explicitly labelled | Gives a real, testable interaction without pretending to be a scheduling engine | Scenario screen + code | Approved as demo |
| D-14 | Use Engineering Blue for primary actions across environments; context accent only for identity | Prevents Enterprise copper from becoming a competing action colour | Enterprise/Scenario screens | Proposed |
| D-15 | Reports keep a paper metaphor, A4 print CSS and visible provenance | Formal, evidence-led output per mission | Report + PDF | Proposed |
| D-16 | Assistant proposals always require confirmation and never claim execution | Trust contract; no backend exists | AI screen + dialog | Proposed |
| D-17 | Synthetic data only, labelled in UI and screenshots | Mission safety rails; no customer data | All screens | Approved boundary |
| D-18 | No production, database, auth, permission or scheduling changes | Explicit mission constraint | Branch diff | Approved boundary |
| D-19 | On mobile, language moves into the More-actions sheet instead of the top bar | Keeps the compact 430px bar to search, theme and brand; language must stay reachable | `28-mobile-menu-fa-dark.png` | Proposed |
| D-20 | Dialogs use physical `left/top: 50%` centring, not logical insets | Logical inset + physical transform pushed RTL dialogs off-screen | Interaction suite “RTL dialog is fully on screen” | Implemented fix |

## Open questions for the owner

1. **Logo on dark:** authorise a transparent or dark-surface logo variant, or keep the white
   plate indefinitely? (D-03)
2. **Assistant avatar:** retire the cartoon mascot and adopt the geometric mark, or keep the
   mascot in a non-AI context? (D-02)
3. **Jalali dates:** should Persian schedules show Jalali, Gregorian, or a user preference?
   (D-04)
4. **Theme catalogue:** keep all six existing skins, migrate them to the two base themes, or
   allow only personal accents? (D-06/D-07)
5. **Token values:** approve or adjust the derived hues, especially the copper text
   (`#9A4C0B`), dark accent (`#4C9AFF`), and context violet/teal. (D-01)
6. **Density default:** is compact the default for Engineering, or standard with per-user
   choice? The prototype defaults to compact.
7. **AI execution:** when/if AI writes are allowed, what audit trail, confirmation text and
   permission model apply? Out of scope here.
8. **Enterprise hierarchy:** the demo uses a flat portfolio; a real org hierarchy requires
   approved product rules and was not invented.
9. **Mobile parity:** confirm that mobile remains review/inspection focused for scheduling.
10. **High-fidelity design tooling:** if the team wants Figma/Design-Workspace source files,
    that is a separate deliverable; this package is the code-based demonstrator.
