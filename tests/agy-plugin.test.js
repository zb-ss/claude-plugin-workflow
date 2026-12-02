/**
 * Layout, sync-drift, hook, and Python workflow tests for the Antigravity (`agy`)
 * plugin bundle under `antigravity/`.
 */

'use strict';

const { describe, it } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('fs');
const path = require('path');
const { execFileSync } = require('child_process');

const { runBuild, COPIED_FILES } = require('../scripts/build-agy');
const { mapAgyToolCall, runAgy } = require('../antigravity/hooks/scrub-guard-agy');
const { buildStartupWarning } = require('../antigravity/hooks/tier-check-agy');

const ROOT = path.resolve(__dirname, '..');
const AGY_ROOT = path.join(ROOT, 'antigravity');

const ALLOWED_MANIFEST_KEYS = new Set([
  'name',
  'displayName',
  'version',
  'description',
  'author',
  'homepage',
  'repository',
  'logo',
  'suggestedPrompts',
  'disabled',
]);

const EXPECTED_AGENTS = [
  'workflow-architect',
  'workflow-completion-guard',
  'workflow-executor',
  'workflow-explorer',
  'workflow-finding-merger',
  'workflow-reviewer-deep',
  'workflow-scope',
  'workflow-security-deep',
  'workflow-test-writer',
  'workflow-verifier',
  'workflow-web-tester',
];

const EXPECTED_SKILLS = [
  'do',
  'implement',
  'plan',
  'record-demo',
  'review',
  'setup',
  'verify',
];

function walkEntries(dir) {
  const out = [];
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const abs = path.join(dir, entry.name);
    out.push({ abs, entry });
    if (entry.isDirectory()) out.push(...walkEntries(abs));
  }
  return out;
}

describe('antigravity build sync', () => {
  it('has zero drift between shared sources and antigravity/', () => {
    const state = runBuild({ check: true });
    assert.deepEqual(
      state.drift,
      [],
      `antigravity/ drifted from shared sources (run node scripts/build-agy.js): ${state.drift.join(', ')}`
    );
  });

  it('contains no symlinks escaping antigravity/', () => {
    for (const { abs, entry } of walkEntries(AGY_ROOT)) {
      if (!entry.isSymbolicLink()) continue;
      const resolved = fs.realpathSync(abs);
      assert.ok(
        resolved.startsWith(AGY_ROOT + path.sep),
        `symlink ${abs} points outside antigravity/ (${resolved}) and breaks subfolder installs`
      );
    }
  });

  it('every copied file matches its source byte-for-byte', () => {
    for (const [srcRel, destRel] of COPIED_FILES) {
      const srcBuf = fs.readFileSync(path.join(ROOT, srcRel));
      const destBuf = fs.readFileSync(path.join(ROOT, destRel));
      assert.ok(srcBuf.equals(destBuf), `${destRel} differs from ${srcRel}`);
    }
  });
});

describe('antigravity manifest, agents, skills, and hooks', () => {
  const manifest = JSON.parse(fs.readFileSync(path.join(AGY_ROOT, 'plugin.json'), 'utf8'));

  it('uses only documented Antigravity plugin.json fields and valid logo', () => {
    for (const key of Object.keys(manifest)) {
      assert.ok(ALLOWED_MANIFEST_KEYS.has(key), `unsupported field in antigravity/plugin.json: ${key}`);
    }
    assert.equal(manifest.name, 'workflow');
    assert.match(manifest.version, /^\d+\.\d+\.\d+$/);
    assert.ok(fs.existsSync(path.join(AGY_ROOT, manifest.logo)), `missing logo: ${manifest.logo}`);
    assert.ok(Array.isArray(manifest.suggestedPrompts) && manifest.suggestedPrompts.length <= 3);
  });

  it('ships all 11 workflow-* agents with valid Antigravity frontmatter and no Claude env vars', () => {
    const files = fs.readdirSync(path.join(AGY_ROOT, 'agents')).filter(f => f.endsWith('.md')).sort();
    assert.deepEqual(files, EXPECTED_AGENTS.map(a => `${a}.md`));

    for (const name of EXPECTED_AGENTS) {
      const text = fs.readFileSync(path.join(AGY_ROOT, 'agents', `${name}.md`), 'utf8');
      assert.ok(text.startsWith('---\n'), `${name}.md missing frontmatter`);
      const end = text.indexOf('\n---', 4);
      const fm = text.slice(4, end);
      assert.match(fm, new RegExp(`^name: ${name}$`, 'm'));
      assert.match(fm, /^description: ".+"$/m);
      assert.match(fm, /^subagent: true$/m);
      assert.match(fm, /^mainAgent: false$/m);
      assert.match(fm, /^tools: \[[a-z_, ]+\]$/m);
      assert.ok(!text.includes('CLAUDE_PLUGIN_ROOT'), `${name}.md still references CLAUDE_PLUGIN_ROOT`);
    }
  });

  it('ships all 7 skills with matching frontmatter names and clean public text', () => {
    const dirs = fs.readdirSync(path.join(AGY_ROOT, 'skills'), { withFileTypes: true })
      .filter(d => d.isDirectory())
      .map(d => d.name)
      .sort();
    assert.deepEqual(dirs, EXPECTED_SKILLS);

    for (const skill of EXPECTED_SKILLS) {
      const skillFile = path.join(AGY_ROOT, 'skills', skill, 'SKILL.md');
      assert.ok(fs.existsSync(skillFile), `missing ${skillFile}`);
      const text = fs.readFileSync(skillFile, 'utf8');
      assert.ok(text.startsWith('---\n'), `${skill}/SKILL.md missing frontmatter`);
      const fm = text.slice(4, text.indexOf('\n---', 4));
      assert.match(fm, new RegExp(`^name: ${skill}$`, 'm'));
      assert.match(fm, /^description:/m);
      for (const banned of ['CLAUDE_PLUGIN_ROOT', '.codex', '~/projects', '~/websites', '~/Videos']) {
        assert.ok(!text.includes(banned), `antigravity/skills/${skill}/SKILL.md contains ${banned}`);
      }
    }
  });

  it('places hooks.json at the plugin root and every referenced script exists', () => {
    const hooks = JSON.parse(fs.readFileSync(path.join(AGY_ROOT, 'hooks.json'), 'utf8'));
    const cfg = hooks['workflow-hooks'];
    assert.ok(cfg, 'missing workflow-hooks key in antigravity/hooks.json');
    assert.deepEqual(Object.keys(cfg).sort(), ['PreToolUse', 'SessionStart']);

    const commands = [
      ...cfg.SessionStart.map(h => h.command),
      ...cfg.PreToolUse.flatMap(g => g.hooks.map(h => h.command)),
    ];
    for (const cmd of commands) {
      const match = cmd.match(/^node\s+(\.\/[^\s]+)$/);
      assert.ok(match, `unexpected hook command shape: ${cmd}`);
      assert.ok(fs.existsSync(path.join(AGY_ROOT, match[1])), `missing hook script: ${match[1]}`);
    }
  });

  it('resolves relative Markdown links in antigravity/README.md and docs/antigravity.md', () => {
    for (const rel of ['antigravity/README.md', 'docs/antigravity.md']) {
      const full = path.join(ROOT, rel);
      const text = fs.readFileSync(full, 'utf8');
      for (const m of text.matchAll(/\]\(([^)\s]+)\)/g)) {
        const target = m[1];
        if (/^[a-z][a-z0-9+.-]*:/i.test(target) || target.startsWith('#')) continue;
        const clean = target.split('#')[0];
        if (!clean) continue;
        assert.ok(
          fs.existsSync(path.resolve(path.dirname(full), clean)),
          `${rel} links to missing ${target}`
        );
      }
    }
  });
});

describe('antigravity hooks (scrub-guard-agy and tier-check-agy)', () => {
  it('maps run_command and github call_mcp_tool payloads accurately', () => {
    const bash = mapAgyToolCall({
      toolCall: { name: 'run_command', args: { CommandLine: 'git push origin feat/x' } },
      cwd: '/tmp',
    });
    assert.equal(bash.tool_name, 'Bash');
    assert.equal(bash.tool_input.command, 'git push origin feat/x');

    const pr = mapAgyToolCall({
      toolCall: {
        name: 'call_mcp_tool',
        args: {
          ServerName: 'github',
          ToolName: 'create_pull_request',
          Arguments: { owner: 'o', repo: 'r', title: 'Add X', body: 'Clean' },
        },
      },
      cwd: '/tmp',
    });
    assert.equal(pr.tool_name, 'mcp__github__create_pull_request');
    assert.equal(pr.tool_input.owner, 'o');

    const nonPublishMcp = mapAgyToolCall({
      toolCall: {
        name: 'call_mcp_tool',
        args: { ServerName: 'github', ToolName: 'list_issues', Arguments: {} },
      },
    });
    assert.equal(nonPublishMcp.tool_name, 'call_mcp_tool');
  });

  it('prints empty stdout for non-publish commands and denies ambiguous chained pushes without emitting allow', () => {
    assert.equal(
      runAgy({ toolCall: { name: 'run_command', args: { CommandLine: 'npm test' } }, cwd: ROOT }),
      ''
    );

    const chained = runAgy({
      toolCall: { name: 'run_command', args: { CommandLine: 'echo hi && git push origin feat/x' } },
      cwd: ROOT,
    });
    const parsed = JSON.parse(chained);
    assert.equal(parsed.decision, 'deny');
    assert.match(parsed.reason, /Scrub gate/);

    // Verify CLI subprocess contract: empty stdout on pass, valid JSON deny on block, fail-open on bad JSON.
    const script = path.join(AGY_ROOT, 'hooks', 'scrub-guard-agy.js');
    const passOut = execFileSync('node', [script], {
      cwd: AGY_ROOT,
      input: JSON.stringify({ toolCall: { name: 'run_command', args: { CommandLine: 'git status' } } }),
      encoding: 'utf8',
    });
    assert.equal(passOut, '');

    const badJsonOut = execFileSync('node', [script], {
      cwd: AGY_ROOT,
      input: 'not-json',
      encoding: 'utf8',
    });
    assert.equal(badJsonOut, '');
  });

  it('tier-check-agy warns only when CLAUDE_WORKFLOW_SCRUB_DENYLIST is unreadable', () => {
    assert.equal(buildStartupWarning({}), '');
    const warn = buildStartupWarning({
      CLAUDE_WORKFLOW_SCRUB_DENYLIST: '/nonexistent/path/to/denylist.txt',
    });
    assert.match(warn, /CLAUDE_WORKFLOW_SCRUB_DENYLIST/);
  });
});

describe('antigravity Python workflows (plan, review, implement)', () => {
  it('passes all Python workflow structural and behavioural tests', () => {
    const pyTest = path.join(__dirname, 'agy_workflows_check.py');
    const out = execFileSync('python3', [pyTest], {
      cwd: ROOT,
      encoding: 'utf8',
      stdio: ['ignore', 'pipe', 'pipe'],
    });
    assert.ok(out !== undefined);
  });
});
