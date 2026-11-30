---
name: cubi-handoff
description: Prepare a precise continuation checkpoint for the next CUBI agent or Qoder session.
---

Prepare a handoff for one continuous CUBI mission.

Include:
- exact repository, branch, HEAD SHA and working-tree state;
- owner-approved mission and priority order;
- completed changes with commit/PR and merge state;
- tests actually run and exact outcomes;
- files touched and any active ownership/agent conflicts;
- remaining blockers with source evidence;
- the single next executable action;
- exact continuation instructions so the next agent resumes from this checkpoint rather than restarting or creating an unrelated task.

Do not describe planned work as completed. Keep it concise enough to preserve tokens.
