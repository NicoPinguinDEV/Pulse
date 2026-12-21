const API = "https://api.github.com";
const token = process.env.GITHUB_TOKEN;
const repository = process.env.GITHUB_REPOSITORY;

if (!token || !repository) {
  throw new Error("GITHUB_TOKEN und GITHUB_REPOSITORY müssen gesetzt sein.");
}

export async function request(endpoint, { method = "GET", body } = {}) {
  const response = await fetch(`${API}${endpoint}`, {
    method,
    headers: {
      Accept: "application/vnd.github+json",
      Authorization: `Bearer ${token}`,
      "X-GitHub-Api-Version": "2022-11-28",
      "Content-Type": "application/json",
      "User-Agent": "Pulse-Repository-Automation"
    },
    body: body === undefined ? undefined : JSON.stringify(body)
  });

  const raw = await response.text();
  let payload = null;
  if (raw) {
    try {
      payload = JSON.parse(raw);
    } catch {
      throw new Error(`GitHub lieferte keine gültige JSON-Antwort für ${endpoint}.`);
    }
  }

  if (!response.ok) {
    const message = payload?.message || response.statusText;
    throw new Error(`GitHub API ${response.status} für ${endpoint}: ${message}`);
  }
  return payload;
}

export async function paginate(endpoint) {
  const items = [];
  for (let page = 1; page <= 20; page += 1) {
    const separator = endpoint.includes("?") ? "&" : "?";
    const result = await request(`${endpoint}${separator}per_page=100&page=${page}`);
    if (!Array.isArray(result)) {
      throw new Error(`Unerwartetes Listenformat von ${endpoint}.`);
    }
    items.push(...result);
    if (result.length < 100) return items;
  }
  throw new Error(`Pagination-Limit für ${endpoint} überschritten.`);
}

export async function syncLabels(definitions) {
  const existing = new Map(
    (await paginate(`/repos/${repository}/labels`)).map((label) => [label.name, label])
  );

  for (const definition of definitions) {
    const current = existing.get(definition.name);
    if (!current) {
      try {
        await request(`/repos/${repository}/labels`, {
          method: "POST",
          body: definition
        });
        console.log(`Label angelegt: ${definition.name}`);
      } catch (error) {
        // Another concurrent issue/PR event may have created the same label after the initial list.
        if (!String(error.message).includes("GitHub API 422")) throw error;
      }
      continue;
    }

    if (
      current.color !== definition.color ||
      (current.description || "") !== (definition.description || "")
    ) {
      await request(
        `/repos/${repository}/labels/${encodeURIComponent(definition.name)}`,
        { method: "PATCH", body: { color: definition.color, description: definition.description } }
      );
      console.log(`Label aktualisiert: ${definition.name}`);
    }
  }
}

export async function syncMilestones(definitions) {
  let existing = new Map(
    (await paginate(`/repos/${repository}/milestones?state=all`)).map((milestone) => [milestone.title, milestone])
  );

  for (const definition of definitions) {
    const current = existing.get(definition.title);
    if (!current) {
      try {
        const created = await request(`/repos/${repository}/milestones`, {
          method: "POST",
          body: definition
        });
        existing.set(created.title, created);
        console.log(`Meilenstein angelegt: ${created.title}`);
      } catch (error) {
        if (!String(error.message).includes("GitHub API 422")) throw error;
        existing = new Map(
          (await paginate(`/repos/${repository}/milestones?state=all`)).map((milestone) => [milestone.title, milestone])
        );
      }
      continue;
    }

    if (current.state !== "open") {
      const reopened = await request(
        `/repos/${repository}/milestones/${current.number}`,
        { method: "PATCH", body: { state: "open" } }
      );
      existing.set(reopened.title, reopened);
    }
  }
  return existing;
}

export { repository };
