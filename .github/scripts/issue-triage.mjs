import fs from "node:fs";
import { paginate, request, repository, syncLabels, syncMilestones } from "./github-api.mjs";

const labelDefinitions = JSON.parse(fs.readFileSync(".github/labels.json", "utf8"));
const milestoneDefinitions = JSON.parse(fs.readFileSync(".github/milestones.json", "utf8"));
await syncLabels(labelDefinitions);
const milestones = await syncMilestones(milestoneDefinitions);

const event = JSON.parse(fs.readFileSync(process.env.GITHUB_EVENT_PATH, "utf8"));
const issue = event.issue;
if (!issue || issue.pull_request) {
  console.log("Kein Issue-Event; Label- und Meilenstein-Synchronisierung abgeschlossen.");
  process.exit(0);
}
if (issue.state !== "open") {
  console.log("Geschlossenes Issue wird nicht automatisch neu eingeordnet.");
  process.exit(0);
}

const areaByName = new Map([
  ["Discord-Bot & Serverintegration", "area:discord"],
  ["Web-Dashboard & Zugriff", "area:dashboard"],
  ["Teamverwaltung & Personalprozesse", "area:team"],
  ["Recruiting & Bewerbungen", "area:recruiting"],
  ["Tickets & Voice-Support", "area:support"],
  ["Moderation & Serversicherheit", "area:security"],
  ["Aufgaben & Zusammenarbeit", "area:collaboration"],
  ["Automatisierung & Intelligence", "area:automation"],
  ["Betrieb, Daten & Wiederherstellung", "area:operations"],
  ["Dokumentation", "area:documentation"],
  ["Unklar / mehrere Bereiche", null],
  ["Bereichsübergreifend", null]
]);

function findFormField(body, names) {
  const lines = String(body || "").split(/\r?\n/);
  const accepted = new Set(names.map((name) => name.toLocaleLowerCase("de-DE")));
  for (let index = 0; index < lines.length; index += 1) {
    const heading = lines[index].trim()
      .replace(/^###\s*/, "")
      .replace(/^\*\*/, "")
      .replace(/\*\*$/, "")
      .trim()
      .toLocaleLowerCase("de-DE");
    if (!accepted.has(heading)) continue;

    for (let valueIndex = index + 1; valueIndex < lines.length; valueIndex += 1) {
      const value = lines[valueIndex].trim();
      if (!value) continue;
      if (value.startsWith("### ") || value.startsWith("**")) break;
      return value;
    }
  }
  return null;
}

const action = event.action;
const desiredLabels = new Set();
const areaValue = findFormField(issue.body, [
  "Betroffener Bereich",
  "Zugehöriger Projektbereich"
]);
const targetAreaLabel = areaValue ? areaByName.get(areaValue) : null;
if (targetAreaLabel) desiredLabels.add(targetAreaLabel);

const title = String(issue.title || "").trim();
if (/^\[Bug\]/i.test(title)) {
  desiredLabels.add("type:bug");
  desiredLabels.add("bug");
} else if (/^\[Feature\]/i.test(title)) {
  desiredLabels.add("type:feature");
  desiredLabels.add("enhancement");
}
if (action === "opened" || action === "reopened") {
  desiredLabels.add("status:needs-triage");
}

const currentAreaLabels = (issue.labels || [])
  .map((label) => typeof label === "string" ? label : label.name)
  .filter((name) => name && name.startsWith("area:"));
const staleAreaLabels = currentAreaLabels.filter((name) => name !== targetAreaLabel);
for (const staleLabel of staleAreaLabels) {
  await request(
    `/repos/${repository}/issues/${issue.number}/labels/${encodeURIComponent(staleLabel)}`,
    { method: "DELETE" }
  );
}

if (desiredLabels.size) {
  await request(`/repos/${repository}/issues/${issue.number}/labels`, {
    method: "POST",
    body: { labels: [...desiredLabels] }
  });
}

if (action === "opened") {
  const owner = repository.split("/")[0];
  const assignees = issue.assignees || [];
  if (assignees.length === 0) {
    await request(`/repos/${repository}/issues/${issue.number}/assignees`, {
      method: "POST",
      body: { assignees: [owner] }
    });
    console.log(`Issue #${issue.number} automatisch ${owner} zugewiesen.`);
  }

  if (!issue.milestone) {
    const backlog = milestones.get("Backlog");
    if (backlog) {
      await request(`/repos/${repository}/issues/${issue.number}`, {
        method: "PATCH",
        body: { milestone: backlog.number }
      });
      console.log(`Issue #${issue.number} dem Meilenstein Backlog zugeordnet.`);
    }
  }
}

console.log(
  `Issue #${issue.number}: Bereich=${areaValue || "nicht angegeben"}, Aktion=${action}, Labels=${[...desiredLabels].join(", ") || "keine"}`
);
