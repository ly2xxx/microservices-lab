if (typeof document !== "undefined") {
  const $ = (id: string): any => document.getElementById(id);
  let data: GraphData | null = null;
  let selectedRegion: string | null = null;
  let current: Graph | null = null;
  let currentMe: Me | null = null;
  let openConversationId: string | null = null;
  // A 401 from any read: the page's own login form (the server sends no Basic challenge to this page), saying why
  // when someone was logged in (loginMessage); logout comes here too. Nothing of the last account stays.
  function showLogin(message: string = ""): void {
    const form = document.getElementById("login");
    if (form) form.hidden = false;
    if (message !== "") $("login-error").textContent = message;
    document.body.classList.add("login-only");
    for (const id of ["learners", "progress", "conversations", "tutor-main"]) {
      const view = document.getElementById(id);
      if (view) view.hidden = true;
    }
    clearViews();
  }
  // Every view back to empty: no one named, no history, no learners, drawers shut.
  function clearViews(): void {
    currentMe = null;
    openConversationId = null;
    $("identity").hidden = true;
    $("logout").hidden = true;
    $("chat").hidden = true;
    $("history-toggle").hidden = true;
    $("admin-toggle").hidden = true;
    $("identity-name").textContent = "";
    $("identity-role").textContent = "";
    $("learner-token").textContent = "";
    $("ask-status").textContent = "";
    $("messages").replaceChildren();
    $("conversation-list").replaceChildren();
    $("progress-rows").replaceChildren();
    $("learner-list").replaceChildren();
    ($("view-as") as HTMLSelectElement).value = "";
    closeAdminDrawer();
    closeHistoryDrawer();
  }
  // The header's chip: who is logged in (and whom an admin views as), with Log out beside it.
  function renderIdentity(): void {
    const chip = identityChip(currentMe, selectedLearnerName(document));
    $("identity").hidden = chip === null;
    $("identity-name").textContent = chip ? chip.name : "";
    $("identity-role").textContent = chip ? chip.role : "";
    $("view-as-stop").hidden = !(chip && chip.readOnly);
    $("logout").hidden = chip === null;
  }
  async function api<T = any>(path: string, options: any = {}): Promise<T> {
    const headers = new Headers((options && options.headers) || {});
    headers.set("X-Requested-With", "aws-assist-ui");
    const init = Object.assign({ cache: "no-store" }, options || {});
    if (init.body !== undefined && typeof init.body !== "string") {  // an object: sent as JSON
      init.method = init.method || "POST";
      headers.set("Content-Type", "application/json");
      init.body = JSON.stringify(init.body);
    }
    const response = await fetch(path, { ...init, headers });
    if (loginView(null, response.status) === "login") {
      showLogin(loginMessage(currentMe, response.status));
    }
    let body = null;
    try { body = await response.json(); } catch (e) { /* not JSON */ }
    if (!response.ok) {
      const error: any = new Error((body && body.error) || response.status + " " + response.statusText);
      error.status = response.status;
      const requestId = response.headers.get("X-Request-Id");
      if (requestId) error.request_id = requestId;
      throw error;
    }
    return body;
  }
  const element = <K extends keyof HTMLElementTagNameMap>(name: K, text?: string | null, className?: string) => {
    const node = document.createElement(name);
    if (text !== undefined && text !== null) node.textContent = text;
    if (className) node.className = className;
    return node;
  };
  const svgElement = (name: string, attributes?: Record<string, any>) => {
    const element = document.createElementNS(SVG_NS, name);
    for (const [key, value] of Object.entries(attributes || {})) element.setAttribute(key, value);
    return element;
  };
  function renderRegionSelect(regions: string[], selected: string | null) {
    const select = $("region");
    select.replaceChildren();
    for (const region of regions) {
      const option = document.createElement("option");
      option.value = region;
      option.textContent = region;
      select.appendChild(option);
    }
    select.value = selected;
  }
  function renderErrors(graph: Graph | null, message?: string) {
    const box = $("errors");
    box.replaceChildren();
    const lines = message ? [message] : ((graph && graph.errors) || []).map((e: GraphError) => e.step + ": " + e.error);
    for (const line of lines) {
      const div = document.createElement("div");
      div.textContent = line;
      box.appendChild(div);
    }
  }
  function render(graph: Graph | null) {
    current = graph;
    const svg = $("diagram");
    svg.replaceChildren();
    const out = layout(graph || { nodes: [], edges: [] });
    svg.setAttribute("width", out.width);
    svg.setAttribute("height", out.height);
    svg.setAttribute("viewBox", `0 0 ${out.width} ${out.height}`);
    for (const title of out.titles) {
      const text = svgElement("text", { x: title.x, y: MARGIN + 6, class: "column-title" });
      text.textContent = COLUMN_TITLES[title.kind] || title.kind;
      svg.appendChild(text);
    }
    const edgeLayer = svgElement("g");
    const labelLayer = svgElement("g");
    const nodeLayer = svgElement("g");
    for (const edge of out.edges) {
      edgeLayer.appendChild(svgElement("path", { class: "edge", d: edge.d, "data-from": edge.from, "data-to": edge.to }));
      if (edge.label) {
        const label = svgElement("text", { x: edge.labelX, y: edge.labelY, class: "edge-label",
          "data-from": edge.from, "data-to": edge.to });
        label.textContent = edge.label;
        labelLayer.appendChild(label);
      }
    }
    for (const node of out.nodes) {
      const group = svgElement("g", { class: "node" + (node.flags.length ? " flagged" : ""), "data-id": node.id,
        transform: `translate(${node.x - NODE_WIDTH / 2} ${node.y - NODE_HEIGHT / 2})`,
        style: `color: var(--${node.kind})`, tabindex: "0" });
      const tooltip = svgElement("title");
      tooltip.textContent = node.label + " (" + node.id + ")";
      group.appendChild(tooltip);
      group.appendChild(svgElement("rect", { class: "box", width: NODE_WIDTH, height: NODE_HEIGHT, rx: 7 }));
      group.appendChild(svgElement("rect", { class: "stripe", width: 5, height: NODE_HEIGHT - 2, x: 1, y: 1, rx: 3 }));
      const name = svgElement("text", { x: 14, y: 18, class: "name" });
      name.textContent = shorten(node.label, 23);
      const sub = svgElement("text", { x: 14, y: 34, class: "sub" });
      sub.textContent = shorten(subtitle(node), 27);
      group.append(name, sub);
      group.addEventListener("click", () => selectNode(node.id));
      group.addEventListener("keydown", (event: KeyboardEvent) => { if (event.key === "Enter") selectNode(node.id); });
      nodeLayer.appendChild(group);
    }
    svg.append(edgeLayer, nodeLayer, labelLayer);
    renderErrors(graph);
  }
  function selectNode(id: string) {
    const node = (current!.nodes || []).find((n) => n.id === id);
    if (!node) return;
    const linked = new Set(neighbours(current!, id));
    for (const element of $("diagram").querySelectorAll("path.edge, text.edge-label")) {
      element.classList.toggle("highlight", element.dataset.from === id || element.dataset.to === id);
    }
    for (const group of $("diagram").querySelectorAll("g.node")) {
      group.classList.toggle("selected", group.dataset.id === id);
      group.classList.toggle("dim", group.dataset.id !== id && !linked.has(group.dataset.id));
    }
    const body = $("detail-body");
    body.replaceChildren();
    body.classList.remove("muted");
    const title = document.createElement("h2");
    title.textContent = node.label;
    const list = document.createElement("dl");
    const add = (term: string, value: any, className?: string) => {
      const dt = document.createElement("dt");
      dt.textContent = term;
      const dd = document.createElement("dd");
      dd.textContent = value;
      if (className) dd.className = className;
      list.append(dt, dd);
    };
    add("kind", node.kind);
    add("id", node.id);
    if (node.flags && node.flags.length) add("flags", node.flags.join(", "), "flag");
    for (const [key, value] of Object.entries(node.detail || {})) if (value !== "") add(key, value);
    const heading = document.createElement("div");
    heading.className = "muted";
    heading.textContent = linked.size ? "Connected to" : "Not connected to anything AWS records";
    const ul = document.createElement("ul");
    for (const edge of current!.edges || []) {
      if (edge.from !== id && edge.to !== id) continue;
      const other = (current!.nodes || []).find((n) => n.id === (edge.from === id ? edge.to : edge.from));
      const li = document.createElement("li");
      li.textContent = (edge.from === id ? "→ " : "← ") + (other ? other.label : "?") + (edge.label ? " (" + edge.label + ")" : "");
      ul.appendChild(li);
    }
    body.append(title, list, heading, ul);
    if (canExplain(currentMe)) {
      const explain = element("button", "Explain this");
      explain.id = "explain";
      explain.type = "button";
      explain.addEventListener("click", () => anchorNode(node));
      body.appendChild(explain);
    }
  }
  // ---------------------------------------------------------------- the Tutor tab
  function jumpToNode(id: string) {
    const region = data ? regionOfNode(data, id) : null;
    if (region && region !== selectedRegion) {
      selectedRegion = region;
      renderRegionSelect(data!.regions || [], selectedRegion);
      renderRegion();
    }
    selectNode(id);
  }
  function renderProgress(progress: Progress) {
    const list = $("progress-rows");
    list.replaceChildren();
    for (const row of progressRows(progress)) {
      list.appendChild(element("li", row.domain + " (" + row.weight + "%): " + row.quiz_correct + "/" + row.quiz_total +
        " quiz answers right · " + row.topics_seen + (row.topics_seen === 1 ? " topic" : " topics")));
    }
  }
  async function loadProgress() {
    try { renderProgress(await api("/api/progress" + learnerQuery(currentMe, document))); } catch (e) { /* the strip stays as it was */ }
  }
  function conversationLabel(conversation: Conversation) {
    return (conversation.title || conversation.mode) + " · " + String(conversation.created_at || "").slice(0, 16).replace("T", " ");
  }
  function renderConversations(conversations: Conversation[]) {
    const list = $("conversation-list");
    list.replaceChildren();
    for (const conversation of conversations) {
      const button = element("button", conversationLabel(conversation), conversation.id === openConversationId ? "open" : "");
      button.type = "button";
      button.addEventListener("click", () => openConversation(conversation.id));
      const item = element("li");
      item.appendChild(button);
      list.appendChild(item);
    }
  }
  async function loadConversations() {
    renderConversations(await api("/api/conversations" + learnerQuery(currentMe, document)));
  }
  function renderAnswer(message: Message) {
    const answer = message.answer || {};
    const card = element("div", null, "answer");
    for (const section of answerSections(answer)) {
      const block = element("div");
      block.appendChild(element("h3", section));
      if (section === "summary") block.appendChild(element("p", answer.summary));
      if (section === "key concepts") {
        const ul = element("ul");
        for (const concept of answer.key_concepts || []) ul.appendChild(element("li", concept));
        block.appendChild(ul);
      }
      if (section === "in this cluster") {
        const items = answer.in_this_cluster || [];
        if (!items.length) block.appendChild(element("p", "Nothing in this cluster bears on this.", "muted"));
        const ul = element("ul");
        for (const evidence of items) {
          const li = element("li");
          const link = element("button", evidence.node_id, "node-link");
          link.type = "button";
          link.addEventListener("click", () => jumpToNode(evidence.node_id));
          li.append(link, document.createTextNode(": " + evidence.why));
          ul.appendChild(li);
        }
        block.appendChild(ul);
      }
      if (section === "architect lens") {
        const dl = element("dl");
        for (const [pillar, text] of Object.entries(answer.architect_lens || {})) dl.append(element("dt", pillar), element("dd", text));
        block.appendChild(dl);
      }
      if (section === "exam-domain badge") block.appendChild(element("span", answer.exam_domain + " · confidence " + answer.confidence, "badge"));
      if (section === "common traps") {
        const ul = element("ul");
        for (const trap of answer.common_traps || []) ul.appendChild(element("li", trap));
        block.appendChild(ul);
      }
      if (section === "check question") {
        if (answer.check) block.appendChild(renderCheck(message, answer.check));
        else block.appendChild(element("p", "No check question in this answer (ask in quiz mode for one).", "muted"));
      }
      if (section === "sources") {
        const ul = element("ul");
        for (const citation of answer.citations || []) ul.appendChild(element("li", citation.chunk_id + " (" + citation.source + ")"));
        block.appendChild(ul);
      }
      card.appendChild(block);
    }
    const toolEvidence = renderToolEvidence(answer);
    if (toolEvidence) card.appendChild(toolEvidence);
    return card;
  }
  // A tool-grounded answer's live evidence, as its own section. Text only: every node is built from textContent.
  function renderToolEvidence(answer: Answer) {
    const calls = toolCitations(answer);
    if (!calls.length) return null;
    const section = document.createElement("section");
    section.className = "answer tools";
    const title = document.createElement("h3");
    title.textContent = "Tool evidence";
    const ul = document.createElement("ul");
    for (const citation of calls) {
      const li = document.createElement("li");
      const tool = document.createElement("strong");
      tool.textContent = citation.tool!;
      const source = document.createElement("span");
      source.textContent = citation.source || citation.chunk_id || "";
      li.append(tool, document.createTextNode(" "), source);
      ul.appendChild(li);
    }
    section.append(title, ul);
    return section;
  }
  function renderCheck(message: Message, check: CheckQuestion) {
    const form = element("form");
    const fieldset = element("fieldset");
    fieldset.appendChild(element("legend", check.question));
    const name = "check-" + message.id;
    (check.options || []).slice(0, 4).forEach((option: string, index: number) => {
      const label = element("label");
      const radio = document.createElement("input");
      radio.type = "radio";
      radio.name = name;
      radio.value = String(index);
      radio.checked = message.quiz_choice === String(index);
      label.append(radio, document.createTextNode(" " + option));
      fieldset.appendChild(label);
    });
    const submit = element("button", "Check my answer");
    submit.type = "submit";
    const result = element("p", message.quiz_choice !== null && message.quiz_choice !== undefined ? "You answered this one." : "", "muted");
    submit.disabled = message.quiz_choice !== null && message.quiz_choice !== undefined;
    submit.setAttribute("data-check-answer", "");  // hidden in view-as (applyViewAs)
    submit.hidden = !!selectedLearnerName(document);
    form.append(fieldset, submit, result);
    form.addEventListener("submit", async (event: SubmitEvent) => {
      event.preventDefault();
      const picked = form.querySelector("input[name='" + name + "']:checked");
      if (!picked) { result.textContent = "Pick an answer first."; return; }
      submit.disabled = true;
      try {
        const outcome = await api("/api/messages/" + message.id + "/quiz", { body: { choice: Number((picked as HTMLInputElement).value) } });
        result.textContent = checkResultText(outcome, check.options);
        loadProgress();
      } catch (error: any) {
        result.textContent = errorText(error);
      }
    });
    return form;
  }
  function renderMessage(message: Message) {
    const article = element("article");
    article.append(element("p", message.question, "question"), renderAnswer(message));
    return article;
  }
  async function openConversation(id: string) {
    openConversationId = id;
    const conversationId = id;
    const body = await api("/api/conversations/" + conversationId + learnerQuery(currentMe, document));
    const box = $("messages");
    box.replaceChildren();
    box.classList.remove("muted");
    for (const message of body.messages) box.appendChild(renderMessage(message));
    if (!body.messages.length) box.appendChild(element("p", "Ask your first question below.", "muted"));
    $("ask").hidden = !!selectedLearnerName(document);  // never in view-as: it is read-only
    loadConversations();  // re-marks the open one
    return body;
  }
  async function ask(question: string) {
    $("send").disabled = true;
    $("ask-status").textContent = "Thinking… (this can take a minute)";
    try {
      const body = await api("/api/conversations/" + openConversationId + "/messages", { body: { question } });
      const box = $("messages");
      if (box.querySelector("p.muted") && !box.querySelector("article")) box.replaceChildren();
      box.appendChild(renderMessage(body.message));
      $("question").value = "";
      $("ask-status").textContent = "";
      loadProgress();
    } catch (error: any) {
      $("ask-status").textContent = errorText(error);
    } finally {
      $("send").disabled = false;
    }
  }
  async function newConversation(mode: string, title: string, nodeId?: string) {
    const chosen = mode || conversationMode($("practice").checked, $("mode").value);
    const body: any = { mode: chosen, title: title || "" };
    if (nodeId) body.node_id = nodeId;
    const conversation = await api("/api/conversations", { body });
    await openConversation(conversation.id);
    return conversation;
  }
  async function anchorNode(node: GraphNode) {
    try {
      await newConversation("learn", node.label, node.id);
      showChat(document);
      document.getElementById("question").focus();
      document.getElementById("ask-status").textContent = nodeAnchorText(node);
    } catch (error: any) {
      $("ask-status").textContent = errorText(error);
    }
  }
  async function loadMe() {
    try {
      currentMe = await api("/api/me");
    } catch (error: any) {
      currentMe = null;  // no history store (503): the diagram only
      return;
    }
    const chat = document.getElementById("chat");
    if (chat) chat.hidden = !chatVisible(currentMe, selectedLearnerName(document));
    const toggle = document.getElementById("history-toggle");
    if (toggle) {
      const namedLearner = currentMe && typeof currentMe.name === "string" && currentMe.name.length > 0;
      toggle.hidden = !(namedLearner || currentMe!.admin === true);
      toggle.setAttribute("aria-expanded", "false");
    }
    const drawer = document.getElementById("history-drawer");
    if (drawer) drawer.hidden = true;
    document.getElementById("admin-toggle").hidden = !currentMe!.admin;
    const admin = !!currentMe!.admin;
    $("learners").hidden = !admin;
    for (const id of ["progress", "conversations", "tutor-main"]) $(id).hidden = admin;  // the admin cannot ask
    if (!admin) {  // only the admin views as someone else
      $("view-as").hidden = true;
      $("view-as-banner").hidden = true;
    }
    if (admin) {
      loadLearners();
    } else if (canExplain(currentMe)) {
      loadConversations();
      loadProgress();
    }
    renderIdentity();
  }
  // ---------------------------------------------------------------- the admin's learners
  function learnerRow(learner: LearnerRow) {
    const item = element("li");
    item.dataset.name = learner.name;
    const label = element("span", learner.name + (learner.disabled ? " (disabled: true)" : ""));
    item.appendChild(label);
    item.appendChild(element("span", roleLabel(learner.role), "role"));
    if (isOwnRow(currentMe, learner)) {
      return item;  // the server refuses Disable and New token on your own account (409)
    }
    if (!learner.disabled) {
      const disable = element("button", "Disable");
      disable.type = "button";
      disable.addEventListener("click", async () => {
        try {
          await api("/api/admin/learners/" + encodeURIComponent(learner.name) + "/disable", { method: "POST" });
          label.textContent = learner.name + " (disabled: true)";
          disable.remove();
        } catch (error: any) {
          $("learner-token").textContent = errorText(error);
        }
      });
      item.appendChild(disable);
    }
    const newToken = element("button", newTokenButtonLabel(learner));
    newToken.type = "button";
    newToken.addEventListener("click", async () => {
      try {
        const body = await requestNewToken(learner.name, confirm, api);
        if (body === null) return;
        const applied = applyTokenReset(learner, body.token);
        document.querySelector("#learner-token")!.textContent = applied.message;
        item.replaceWith(learnerRow({ ...learner, ...applied.learner }));  // redrawn enabled, same role
      } catch (error: any) {
        $("learner-token").textContent = errorText(error);
      }
    });
    item.appendChild(newToken);
    return item;
  }
  // A failed list says so, with a Retry (it used to stay silently empty).
  function renderLearnerListError(error: unknown) {
    const list = document.getElementById("learner-list");
    list.replaceChildren();
    const item = document.createElement("li");
    item.className = "error";
    item.textContent = errorText(error);
    const retry = document.createElement("button");
    retry.id = "learners-retry";
    retry.type = "button";
    retry.textContent = "Retry";
    retry.addEventListener("click", () => {
      loadLearners();
    });
    item.appendChild(retry);
    list.appendChild(item);
  }
  async function loadLearners() {
    const list = document.getElementById("learner-list");
    let learners;
    try {
      learners = await api("/api/admin/learners");
    } catch (error: any) {
      renderLearnerListError(error);
      return;
    }
    list.replaceChildren();
    for (const learner of learners) list.appendChild(learnerRow(learner));
    populateViewAs(document, learners);  // every learner, disabled ones too
    renderIdentity();  // the view-as choice may have gone with the reload
  }
  async function addLearner(name: string, role: string) {
    const output = $("learner-token");
    output.textContent = "";
    try {
      const body = await api("/api/admin/learners", { body: { name, role } });
      // Shown once: the server keeps only its SHA-256.
      output.textContent = "Token for " + body.name + " (shown once, give it to them now): " + body.token;
      loadLearners();  // the list and the view-as choices
      $("learner-name").value = "";
      ($("learner-role") as HTMLSelectElement).value = "learner";
    } catch (error: any) {
      output.textContent = error.status === 409 ? errorText({ message: "duplicate learner", request_id: error.request_id }) : errorText(error);
    }
  }
  function renderRegion() {
    render(data ? graphForRegion(data, selectedRegion) : null);
  }
  async function load(refresh: boolean) {
    $("refresh").disabled = true;
    $("generated").textContent = "Collecting…";
    try {
      const response = await fetch(refresh ? "/api/graph?refresh=1" : "/api/graph",
                                   { cache: "no-store", headers: { "X-Requested-With": "aws-assist-ui" } });
      if (loginView(null, response.status) === "login") {
        showLogin(loginMessage(currentMe, response.status));
        $("generated").textContent = "";
        return;
      }
      if (!response.ok) {
        let message = response.status + " " + response.statusText;
        try { message = (await response.json()).error || message; } catch (e) { /* not JSON */ }
        const error: any = new Error(message);
        const requestId = response.headers.get("X-Request-Id");
        if (requestId) error.request_id = requestId;
        throw error;
      }
      data = await response.json() as GraphData;
      const regions = data.regions || [];
      if (!regions.includes(selectedRegion as string)) selectedRegion = regions[0] || null;
      renderRegionSelect(regions, selectedRegion);
      $("generated").textContent = data.generated ? "Generated " + data.generated.slice(0, 19).replace("T", " ") + " UTC" : "";
      renderRegion();
    } catch (error: any) {
      $("generated").textContent = "";
      renderErrors(null, errorText(error));
    } finally {
      $("refresh").disabled = false;
    }
  }
  function applyPracticeVisibility() {
    const visible = practiceVisibility($("practice").checked);
    $("progress").hidden = !visible.progress;
    $("mode").hidden = !visible.mode;
  }
  $("refresh").addEventListener("click", () => load(true));
  $("practice").addEventListener("change", applyPracticeVisibility);
  const historyToggle = document.getElementById("history-toggle");
  const historyDrawer = document.getElementById("history-drawer");
  const historyClose = document.getElementById("history-close");
  historyToggle.addEventListener("click", () => {
    if (historyDrawer.hidden) openHistoryDrawer(); else closeHistoryDrawer();
  });
  historyClose.addEventListener("click", closeHistoryDrawer);
  const adminDrawer = document.getElementById("admin-drawer");
  document.getElementById("admin-toggle").addEventListener("click", () => {
    if (adminDrawer.hidden) openAdminDrawer(); else closeAdminDrawer();
  });
  document.getElementById("admin-close").addEventListener("click", closeAdminDrawer);
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      closeAdminDrawer();
      closeHistoryDrawer();
    }
  });
  $("new-conversation").addEventListener("click", () => newConversation($("mode").value, "").catch((e) => {
    $("ask-status").textContent = errorText(e);
  }));
  $("ask").addEventListener("submit", (event: SubmitEvent) => {
    event.preventDefault();
    const question = $("question").value.trim();
    if (question && openConversationId) ask(question);
  });
  $("view-as").addEventListener("change", (event: Event) => {
    applyViewAs(document, (event.target as HTMLSelectElement).value);
    renderIdentity();
    if ((event.target as HTMLSelectElement).value) closeAdminDrawer();  // the learner's chat comes into sight
    openConversationId = null;
    $("messages").replaceChildren(element("p", "Pick a conversation to read it.", "muted"));
    if ((event.target as HTMLSelectElement).value) {
      loadProgress();
      loadConversations();
    }
  });
  // Stop viewing as: back to the admin's own view, as if "— pick a learner —" were chosen.
  $("view-as-stop").addEventListener("click", () => {
    ($("view-as") as HTMLSelectElement).value = "";
    $("view-as").dispatchEvent(new Event("change"));
  });
  $("add-learner-form").addEventListener("submit", (event: SubmitEvent) => {
    event.preventDefault();
    const name = $("learner-name").value.trim();
    if (name) addLearner(name, ($("learner-role") as HTMLSelectElement).value);
  });
  applyPracticeVisibility();
  loadMe();
  $("region").addEventListener("change", (event: Event) => { selectedRegion = (event.target as HTMLSelectElement).value; renderRegion(); });
  load(false);
  const loginForm = document.getElementById("login");
  if (loginForm) {
    loginForm.addEventListener("submit", async (event) => {
      event.preventDefault();
      const error = document.getElementById("login-error");
      if (error) error.textContent = "";
      try {
        await api("/api/login", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            name: (document.getElementById("login-name") as HTMLInputElement).value,
            password: (document.getElementById("login-password") as HTMLInputElement).value,
          }),
        });
      } catch (failure: any) {
        if (error) error.textContent = errorText(failure.status === 401 ? { message: "invalid credentials", request_id: failure.request_id } : failure);
        showLogin();
        return;
      }
      await loadMe();
      window.location.reload();  // the graph and every view, now with the session cookie
    });
  }
  const logoutButton = document.getElementById("logout");
  if (logoutButton) {
    logoutButton.addEventListener("click", async (event) => {
      event.preventDefault();
      try {
        await api("/api/logout", { method: "POST" });
      } catch (failure: any) {  // the session may still be live: say so rather than look logged out
        $("identity-role").textContent = "Log out failed: " + failure.message
          + (failure.request_id ? " (request " + failure.request_id + ")" : "");
        return;
      }
      (document.getElementById("login-password") as HTMLInputElement).value = "";
      showLogin();
    });
  }
}
