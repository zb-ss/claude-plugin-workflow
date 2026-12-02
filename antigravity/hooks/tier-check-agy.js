#!/usr/bin/env node
/**
 * Antigravity (`agy`) SessionStart hook: read-only scrub-denylist health check.
 *
 * Prints nothing when healthy; injects a single `systemMessage` step only when
 * `CLAUDE_WORKFLOW_SCRUB_DENYLIST` is set to an unreadable file path.
 * Never blocks session startup.
 */

'use strict';

function buildStartupWarning(env = process.env) {
  try {
    const { inspect } = require('../lib/tier-setup');
    const status = inspect({ env });
    if (status && status.denylist && status.denylist.status === 'unreadable') {
      const configured = status.denylist.configured || 'CLAUDE_WORKFLOW_SCRUB_DENYLIST';
      return (
        `workflow plugin: CLAUDE_WORKFLOW_SCRUB_DENYLIST (${configured}) is not readable; ` +
        'the scrub gate will check structural markers only until the path is fixed (run /setup for details).'
      );
    }
  } catch {
    // Never block session start.
  }
  return '';
}

if (require.main === module) {
  const warning = buildStartupWarning(process.env);
  if (warning) {
    process.stdout.write(
      JSON.stringify({
        injectSteps: [{ systemMessage: { systemMessage: warning } }],
      }) + '\n'
    );
  }
  process.exitCode = 0;
}

module.exports = { buildStartupWarning };
