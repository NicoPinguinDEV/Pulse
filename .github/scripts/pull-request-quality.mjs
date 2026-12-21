import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { spawnSync } from "node:child_process";
import { paginate, request, repository, syncLabels } from "./github-api.mjs";

const definitions = JSON.parse(fs.readFileSync(".github/labels.json", "utf8"));

const event = JSON.parse(fs.readFileSync(process.env.GITHUB_EVENT_PATH, "utf8"));
const pull = event.pull_request;
if (!pull) throw new Error("Pull-Request-Payload fehlt.");

const title = String(pull.title || "");
const headRepository = pull.head?.repo?.full_name || "";
const actor = String(event.sender?.login || process.env.GITHUB_ACTOR || "");
const canWriteLabels =
  headRepository.toLowerCase() === repository.toLowerCase() &&
  actor.toLowerCase() !== "dependabot[bot]";

function isPermissionDenied(error) {
  return /GitHub API 403\b/.test(String(error?.message || error));
}
const titleMatch = title.match(/^(feat|fix|docs|refactor|perf|test|build|ci|chore|revert|security)(\([a-z0-9][a-z0-9._/-]*\))?(!)?:\s+\S.{2,}$/i);
let qualityFailed = false;
if (!titleMatch) {
  console.error("::error title=Ungültiger PR-Titel::Bitte Conventional-Commit-Format verwenden, z. B. feat(team): Schichtübersicht verbessern oder fix(tickets): Fehler beim Schließen beheben.");
  qualityFailed = true;
}

const changedFiles = await paginate(
  `/repos/${repository}/pulls/${pull.number}/files`
);
if (canWriteLabels) {
  try {
    await syncLabels(definitions);
    const desiredLabels = new Set();
    const kind = titleMatch?.[1]?.toLowerCase();

    const typeLabels = {
      feat: ["type:feature", "enhancement"],
      fix: ["type:bug", "bug"],
      docs: ["type:documentation", "documentation"],
      refactor: ["type:maintenance"],
      perf: ["type:performance"],
      test: ["type:testing"],
      build: ["type:maintenance"],
      ci: ["type:maintenance", "github_actions"],
      chore: ["type:maintenance"],
      revert: ["type:bug"],
      security: ["type:security"]
    };
    for (const label of typeLabels[kind] || []) desiredLabels.add(label);

    function addAreaForPath(filePath) {
      const p = filePath.toLowerCase();

      if (
        p.startsWith("cogs/") ||
        p === "main.py" ||
        /^pulse_(discord|command|server|guild|voice|automod|antinuke)/.test(p)
      ) desiredLabels.add("area:discord");

      if (
        p.startsWith("pulse_web/") ||
        p.startsWith("static/") ||
        p.startsWith("templates/") ||
        ["webserver.py", "pulse_pro.py", "pulse_ultimate.py", "pulse_next.py"].includes(p)
      ) desiredLabels.add("area:dashboard");

      if (/team|staff|shift|absence|activity_check|warning|promotion|rank/.test(p))
        desiredLabels.add("area:team");
      if (/application|recruit|career|interview|bewerb/.test(p))
        desiredLabels.add("area:recruiting");
      if (/ticket|voice_support|voice_queue|support/.test(p))
        desiredLabels.add("area:support");
      if (/automod|antinuke|security|safety|profanity|permission|auth/.test(p))
        desiredLabels.add("area:security");
      if (/academy|training|calendar|wiki|task|notification|inbox/.test(p))
        desiredLabels.add("area:collaboration");
      if (/intel|workflow|analytics|forecast|report|metrics/.test(p))
        desiredLabels.add("area:automation");
      if (
        p.startsWith(".github/") ||
        p.startsWith("deploy/") ||
        p.startsWith("systemd/") ||
        p.startsWith("scripts/") ||
        ["dockerfile", "compose.yaml", "vps_deployment.md"].includes(p)
      ) desiredLabels.add("area:operations");
      if (p.startsWith("docs/") || p.endsWith(".md"))
        desiredLabels.add("area:documentation");

      if (p.endsWith(".py")) desiredLabels.add("python");
      if (/requirements(\.lock|\.txt)$/.test(p) || p.endsWith(".lock"))
        desiredLabels.add("dependencies");
    }
    for (const file of changedFiles) addAreaForPath(file.filename);

    const additions = changedFiles.reduce((sum, file) => sum + (file.additions || 0), 0);
    const deletions = changedFiles.reduce((sum, file) => sum + (file.deletions || 0), 0);
    const totalChanges = additions + deletions;
    const sizeLabel = totalChanges <= 50 ? "size:small" : totalChanges <= 250 ? "size:medium" : "size:large";
    desiredLabels.add(sizeLabel);

    const currentIssue = await request(`/repos/${repository}/issues/${pull.number}`);
    const currentLabels = (currentIssue.labels || []).map((label) => label.name);
    const managedReleaseAliases = new Set(["bug", "enhancement", "documentation"]);
    for (const oldLabel of currentLabels) {
      if (
        (/^(area|type|size):/.test(oldLabel) && !desiredLabels.has(oldLabel)) ||
        (managedReleaseAliases.has(oldLabel) && !desiredLabels.has(oldLabel)) ||
        (oldLabel === "python" && !desiredLabels.has(oldLabel)) ||
        (oldLabel === "dependencies" && !desiredLabels.has(oldLabel)) ||
        (oldLabel === "github_actions" && !desiredLabels.has(oldLabel))
      ) {
        await request(
          `/repos/${repository}/issues/${pull.number}/labels/${encodeURIComponent(oldLabel)}`,
          { method: "DELETE" }
        );
      }
    }

    const availableLabels = new Set(
      (await paginate(`/repos/${repository}/labels`)).map((label) => label.name)
    );
    const labelsToAdd = [...desiredLabels].filter((label) => availableLabels.has(label));
    const unavailable = [...desiredLabels].filter((label) => !availableLabels.has(label));
    if (unavailable.length) {
      console.warn(`Noch nicht synchronisierte Labels übersprungen: ${unavailable.join(", ")}`);
    }
    if (labelsToAdd.length) {
      await request(`/repos/${repository}/issues/${pull.number}/labels`, {
        method: "POST",
        body: { labels: labelsToAdd }
      });
    }


  } catch (error) {
    if (!isPermissionDenied(error)) throw error;
    console.warn(`Label-Automatik für PR #${pull.number} übersprungen: GitHub stellt nur Leserechte bereit.`);
  }
} else {
  console.warn(`Label-Automatik für PR #${pull.number} übersprungen: Fork-/Dependabot-Token ist schreibgeschützt.`);
}

const changedScripts = changedFiles.filter((file) => file.filename.endsWith(".mjs"));
if (changedScripts.length) {
  const headSha = String(pull.head?.sha || "");
  const headRepositoryParts = headRepository.split("/");
  if (
    !/^[0-9a-f]{40}$/i.test(headSha) ||
    headRepositoryParts.length !== 2 ||
    !headRepositoryParts.every((part) => /^[A-Za-z0-9_.-]+$/.test(part))
  ) {
    throw new Error("PR-Head-Repository oder Commit-SHA ist ungültig; JavaScript-Syntax kann nicht sicher geprüft werden.");
  }
  const temporaryDirectory = fs.mkdtempSync(path.join(os.tmpdir(), "pulse-pr-syntax-"));
  try {
    for (const file of changedScripts) {
      const encodedPath = file.filename.split("/").map(encodeURIComponent).join("/");
      const rawUrl =
        "https://raw.githubusercontent.com/" + headRepositoryParts[0] + "/" +
        headRepositoryParts[1] + "/" + headSha + "/" + encodedPath;
      const response = await fetch(rawUrl, { headers: { "User-Agent": "Pulse-PR-Quality" } });
      if (!response.ok) {
        throw new Error(`JavaScript-Datei konnte nicht aus dem PR gelesen werden: ${file.filename} (HTTP ${response.status})`);
      }
      const source = Buffer.from(await response.arrayBuffer());      const temporaryFile = path.join(temporaryDirectory, path.basename(file.filename));
      fs.writeFileSync(temporaryFile, source);
      const check = spawnSync("node", ["--check", temporaryFile], { encoding: "utf8" });
      if (check.status !== 0) {
        console.error(`::error file=${file.filename}::JavaScript-Syntaxprüfung fehlgeschlagen.\n${check.stderr || check.stdout}`);
        qualityFailed = true;
      }
    }
  } finally {
    fs.rmSync(temporaryDirectory, { recursive: true, force: true });
  }
}

console.log(
  `PR #${pull.number}: ${changedFiles.length} Dateien, +${additions}/-${deletions}, Labels: ${labelsToAdd.join(", ")}`
);
if (qualityFailed) {
  process.exitCode = 1;
}
