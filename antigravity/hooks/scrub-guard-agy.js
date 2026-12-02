#!/usr/bin/env node
/**
 * Antigravity (`agy`) PreToolUse adapter for the workflow scrub gate.
 *
 * Contract verified against Antigravity CLI:
 * - Print NOTHING (empty stdout, exit 0) to pass a call through untouched.
 *   (Printing "{}" blocks tool calls in agy; printing "allow" bypasses user prompts.)
 * - Print `{"decision":"deny","reason":"..."}` to block a publish that leaks
 *   internal markers or hits an internal error during a publish scan.
 */

'use strict';

const fs = require('fs');
const { classifyTool, run } = require('./scrub-guard-core');

const GITHUB_PUBLISH_TOOLS = new Set([
  'create_pull_request',
  'push_files',
  'create_or_update_file',
  'create_branch',
]);

/**
 * Map an Antigravity PreToolUse payload (`{ toolCall: { name, args }, cwd }`)
 * onto the `{ tool_name, tool_input, cwd }` shape expected by scrub-guard-core.
 */
function mapAgyToolCall(payload) {
  const data = payload && typeof payload === 'object' ? payload : {};
  const call = data.toolCall && typeof data.toolCall === 'object' ? data.toolCall : {};
  const name = String(call.name || '');
  const args = call.args && typeof call.args === 'object' ? call.args : {};
  const cwd = data.cwd || process.cwd();

  if (name === 'run_command') {
    return {
      tool_name: 'Bash',
      tool_input: { command: String(args.CommandLine || '') },
      cwd,
    };
  }

  if (name === 'call_mcp_tool') {
    const server = String(args.ServerName || '');
    const tool = String(args.ToolName || '');
    if ((server === 'github' || server.endsWith('_github')) && GITHUB_PUBLISH_TOOLS.has(tool)) {
      return {
        tool_name: `mcp__github__${tool}`,
        tool_input: args.Arguments && typeof args.Arguments === 'object' ? args.Arguments : {},
        cwd,
      };
    }
    return { tool_name: name, tool_input: {}, cwd };
  }

  const directMatch = name.match(
    /^(?:mcp__)?(?:[A-Za-z0-9_-]*github)[_:]+(create_pull_request|push_files|create_or_update_file|create_branch)$/
  );
  if (directMatch) {
    return {
      tool_name: `mcp__github__${directMatch[1]}`,
      tool_input: args,
      cwd,
    };
  }

  return { tool_name: name, tool_input: {}, cwd };
}

function denyJson(reason) {
  return JSON.stringify({ decision: 'deny', reason });
}

/**
 * Run the adapter on a parsed Antigravity payload.
 * Returns a JSON string to write to stdout, or empty string `""` when allowed.
 */
function runAgy(payload) {
  const mapped = mapAgyToolCall(payload);
  const cls = classifyTool(mapped.tool_name, mapped.tool_input);
  if (!cls.publish) return '';
  try {
    const reason = run(mapped);
    return reason ? denyJson(reason) : '';
  } catch (err) {
    // Fail closed on a publish action — a leak to a public repo is unrecoverable.
    const msg = err && err.message ? err.message : String(err);
    return denyJson(
      `Scrub gate errored (${msg}); blocking the publish to be safe. Re-run after fixing tooling, or push to a private repo.`
    );
  }
}

if (require.main === module) {
  let payload = null;
  try {
    const raw = fs.readFileSync(0, 'utf8') || '';
    if (raw.trim()) payload = JSON.parse(raw);
  } catch {
    // Non-JSON stdin: cannot classify, fail open so ordinary tools never wedge.
    process.exit(0);
  }
  if (payload) {
    const out = runAgy(payload);
    if (out) process.stdout.write(out + '\n');
  }
  process.exit(0);
}

module.exports = { mapAgyToolCall, runAgy, GITHUB_PUBLISH_TOOLS };
