/* ============================================================
   chatbot.js — KAKDA AI Assistant (Hybrid: FastAPI+Gemini + Local KB)
   - Online Mode: POST { message, lang, history } to /api/assistant/chat.
   - Local Knowledge Mode: bilingual (EN/KM/mixed) structured retrieval from
     ./data/portfolio-kb.json when Gemini or the backend is unavailable (503,
     404/405 on static hosts, 502/504, timeout, or network failure).
   - Security: 400 validation and 429 rate-limit responses are NEVER masked by
     fallback. All output text is HTML-escaped before safe Markdown formatting.
   - Multi-turn memory: bounded in-memory history (last 8 exchanges / 16 msgs)
     preserved across language switching and cleared on Clear Chat.
   ============================================================ */
(function () {
  "use strict";

  var CHAT_ENDPOINT = window.CHAT_API_URL || "/api/assistant/chat";
  var KB_ENDPOINT = window.PORTFOLIO_KB_URL || "./data/portfolio-kb.json";
  var MAX_HISTORY_MSGS = 16; // 8 user+assistant turns
  var MAX_TURN_LEN = 1800;
  var MAX_HISTORY_CHARS = 10000;

  var toggle = document.getElementById("chat-toggle");
  var win = document.getElementById("chat-window");
  var closeBtn = document.getElementById("chat-close");
  var clearBtn = document.getElementById("chat-clear");
  var body = document.getElementById("chat-body");
  var form = document.getElementById("chat-form");
  var input = document.getElementById("chat-input");
  var icon = document.getElementById("chat-icon");
  var statusText = document.getElementById("chat-status-text");
  var analyticsEl = document.getElementById("chat-analytics");

  var analytics = { questions: 0, topics: {} };
  var conversationHistory = []; // [{ role: "user"|"assistant", text: "..." }]
  var localState = { lastTopic: null, mode: "online" };
  var kbCache = null;
  var kbPromise = null;

  // Minimal emergency defaults (used only if both API and ./data/portfolio-kb.json are unreachable).
  var FB_DEFAULTS = {
    skills: "Kakda works across **Frontend** (Next.js, React.js, Vue.js, TypeScript, JavaScript, Bootstrap, Tailwind CSS), **Backend** (Java, Spring Boot, PHP, Laravel, REST API), **Database** (PostgreSQL, MySQL, SQL Server, SQLite, DBML/ERD), **Networking** (Cisco, MikroTik, Linux, Wireshark, EVE-NG), **UI/UX** (Figma, V0, Adobe XD, Photoshop), and **AI Tools** (Gemini, DeepSeek, OpenAI, Claude, Cursor, Qoder, Copilot).",
    projects: "Featured projects include **DashStack**, **ShopHub**, **KOFE UI/UX**, **Smart Coffee & Bakery — Backend API**, **Café Customer Web App**, and **Café Staff POS Web App**, along with the **Smart Coffee & Bakery ERP**, **Java Inventory Management System**, and **RUPP Mobile Cafe App**.",
    certificates: "Certificates include C/C++ & OOP, Cisco Packet Tracer, Hardware Specialist, MikroTik MTCNA, UI/UX Design, Web Frontend (ETEC), CCNA (RUPP / Cisco NetAcad), and Data Modeling (JomNumTech). Open the Certificate Gallery to preview them.",
    experience: "Experience includes the **Smart Coffee & Bakery ERP** (full-stack), **Java Inventory Management System** (44 automated tests), **Mobile Cafe App — RUPP** (Team Lead / UI-UX), **ETEC Center** (2023–2025), and **JomNumTech** (2025–2026) training.",
    contact: "You can contact Kakda via email at `theakakda60@gmail.com` or use the Contact form on this page.",
    freelance: "Yes — Kakda is open to freelance projects, junior roles, IT Support/Networking, and internships. Reach him via `theakakda60@gmail.com` or the Contact form.",
    "default": "I don't have verified information about that. You can ask about skills, education, projects, certificates, experience, or contact."
  };

  function T(key, fb) {
    try { if (window.I18N && window.I18N.t) { var v = window.I18N.t(key); if (v != null) return v; } }
    catch (e) {}
    return fb;
  }

  function currentUiLang() {
    try { return (window.I18N && window.I18N.get()) || "en"; }
    catch (e) { return "en"; }
  }

  function loadKB() {
    if (kbCache) return Promise.resolve(kbCache);
    if (kbPromise) return kbPromise;
    if (typeof fetch !== "function") return Promise.resolve(null);
    kbPromise = fetch(KB_ENDPOINT, { cache: "no-cache" })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (data) { kbCache = data; return data; })
      .catch(function () { return null; });
    return kbPromise;
  }

  function hasKhmer(text) {
    return /[\u1780-\u17ff]/.test(text || "");
  }

  function detectReplyLang(query, uiLang) {
    var q = (query || "").trim();
    var ql = q.toLowerCase();
    if (/\b(in khmer|khmer please|answer in khmer)\b/.test(ql) || q.indexOf("ជាខ្មែរ") !== -1 || q.indexOf("ភាសាខ្មែរ") !== -1) return "km";
    if (/\b(in english|english please|answer in english)\b/.test(ql) || q.indexOf("ជាអង់គ្លេស") !== -1) return "en";
    if (hasKhmer(q)) return "km";
    // Multiple Latin words indicate an English sentence even if the UI toggle is set to Khmer.
    var latinWords = q.match(/[a-zA-Z]{2,}/g) || [];
    if (latinWords.length >= 2 || /\b(who|what|which|where|how|are|can|tell|show|explain)\b/.test(ql)) return "en";
    return uiLang === "km" ? "km" : "en";
  }

  function containsAny(ql, words) {
    for (var i = 0; i < words.length; i++) {
      var w = words[i].toLowerCase();
      if (/^[a-z0-9 _-]+$/i.test(w)) {
        var escaped = w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
        var pattern = w.length <= 4
          ? "(^|[^a-z0-9])" + escaped + "($|[^a-z0-9])"
          : "(^|[^a-z0-9])" + escaped;
        if (new RegExp(pattern, "i").test(ql)) return true;
      } else {
        if (ql.indexOf(w) !== -1) return true;
      }
    }
    return false;
  }

  function classifyTopic(t) {
    var ql = (t || "").toLowerCase();
    if (containsAny(ql, ["skill", "tech", "framework", "stack", "language", "database", "network", "ai tool", "ជំនាញ", "បច្ចេកវិទ្យា", "ភាសាកម្មវិធី"])) return "skills";
    if (containsAny(ql, ["project", "portfolio", "smart coffee", "bakery", "erp", "inventory", "mobile cafe", "dashstack", "shophub", "kofe", "pos", "7seven", "lavita", "zando", "គម្រោង", "ស្នាដៃ"])) return "projects";
    if (containsAny(ql, ["education", "rupp", "university", "etec", "jomnumtech", "study", "school", "ការសិក្សា", "សាកលវិទ្យាល័យ", "សិក្សា"])) return "education";
    if (containsAny(ql, ["cert", "ccna", "mikrotik", "packet tracer", "hardware", "diploma", "វិញ្ញាបនបត្រ", "សញ្ញាបត្រ"])) return "certificates";
    if (containsAny(ql, ["experience", "job", "team lead", "បទពិសោធន៍"])) return "experience";
    if (containsAny(ql, ["contact", "email", "telegram", "linkedin", "phone", "reach", "cv", "resume", "ទំនាក់ទំនង", "អ៊ីមែល", "លេខទូរស័ព្ទ"])) return "contact";
    if (containsAny(ql, ["freelance", "hire", "available", "internship", "it support", "support", "ហ្វ្រីឡែន", "ជួល", "ទំនេរ"])) return "freelance";
    if (containsAny(ql, ["who", "about", "kakda", "thea kakda", "introduce", "ជានរណា", "អំពី", "ប្រវត្តិ"])) return "profile";
    return null;
  }

  function findProjectMatch(kb, ql) {
    var items = (kb.projects && kb.projects.items) || [];
    if (!items.length) return null;

    // Specific disambiguation before weighted scoring.
    if (containsAny(ql, ["mobile cafe", "rupp academic", "8-member", "eight-member", "ក្រុមនិស្សិត"])) {
      return items.find(function (p) { return p.id === "mobile_cafe_rupp"; }) || null;
    }
    if (containsAny(ql, ["java inventory", "inventory management", "44 automated", "console app", "csv", "សារពើភ័ណ្ឌ"]) &&
        ql.indexOf("smart coffee") === -1) {
      return items.find(function (p) { return p.id === "java_inventory"; }) || null;
    }
    if (containsAny(ql, ["customer web", "customer app", "smart_coffee_customer"])) {
      return items.find(function (p) { return p.id === "cafe_customer_web"; }) || null;
    }
    if (containsAny(ql, ["staff pos", "pos web", "point of sale", "pos demo"])) {
      return items.find(function (p) { return p.id === "cafe_staff_pos"; }) || null;
    }
    if ((containsAny(ql, ["backend api", "swagger", "openapi", "controller", "sys_smart_cafe_backend"])) &&
        ql.indexOf("erp") === -1) {
      return items.find(function (p) { return p.id === "smart_coffee_backend_api"; }) || null;
    }
    if (containsAny(ql, ["smart coffee", "bakery", "erp", "khqr"])) {
      return items.find(function (p) { return p.id === "smart_coffee_erp"; }) || null;
    }
    if (containsAny(ql, ["dashstack", "admin dashboard"])) {
      return items.find(function (p) { return p.id === "dashstack"; }) || null;
    }
    if (containsAny(ql, ["shophub", "e-commerce storefront", "storefront", "ecommerce"])) {
      return items.find(function (p) { return p.id === "shophub"; }) || null;
    }
    if (containsAny(ql, ["kofe", "owner management ui"])) {
      return items.find(function (p) { return p.id === "kofe_uiux"; }) || null;
    }
    if (containsAny(ql, ["7seven", "lavita", "zando", "laravel 12", "cv project"])) {
      return items.find(function (p) { return p.id === "cv_additional_projects"; }) || null;
    }
    if (containsAny(ql, ["this website", "this portfolio", "portfolio website", "chatbot", "fastapi", "គេហទំព័រ", "ផតហ្វូលីអូ"])) {
      return items.find(function (p) { return p.id === "personal_portfolio"; }) || null;
    }
    return null;
  }

  function formatProjectFollowUp(proj, ql, lang) {
    var stack = (proj.stack || []).join(", ");
    var linksObj = proj.links || {};
    var linkList = Object.keys(linksObj).map(function (k) {
      return "- " + k.replace(/_/g, " ") + ": " + linksObj[k];
    }).join("\n");

    if (containsAny(ql, ["tech", "stack", "technology", "technologies", "used", "built with", "language", "ប្រើបច្ចេកវិទ្យា", "បច្ចេកវិទ្យា"])) {
      return lang === "km"
        ? "**" + proj.name + "** ប្រើបច្ចេកវិទ្យា៖ " + stack + "។"
        : "**" + proj.name + "** uses: " + stack + ".";
    }
    if (containsAny(ql, ["role", "responsibility", "responsibilities", "did you do", "តួនាទី", "ការទទួលខុសត្រូវ"])) {
      var detail = (proj.features && proj.features.length) ? "\n- " + proj.features.join("\n- ") : "";
      return lang === "km"
        ? "តួនាទីរបស់ Kakda ក្នុង **" + proj.name + "**៖ " + (proj.role || "") + "។" + detail
        : "Kakda's role in **" + proj.name + "**: " + (proj.role || "") + "." + detail;
    }
    if (containsAny(ql, ["link", "url", "demo", "repo", "github", "figma", "swagger", "តំណ", "លីង"])) {
      if (!linkList) {
        return lang === "km"
          ? "**" + proj.name + "** មិនមានតំណភ្ជាប់សាធារណៈបន្ថែមនៅលើទំព័រទេ (" + (proj.status || "") + ")។"
          : "**" + proj.name + "** has no public external link listed on the portfolio (" + (proj.status || "") + ").";
      }
      return (lang === "km" ? "តំណភ្ជាប់សម្រាប់ **" : "Verified links for **") + proj.name + "**:\n" + linkList;
    }
    if (containsAny(ql, ["feature", "features", "do", "does", "មុខងារ"])) {
      var feats = (proj.features || []).map(function (f) { return "- " + f; }).join("\n");
      return (lang === "km" ? "មុខងារសំខាន់ៗរបស់ **" : "Main features of **") + proj.name + "**:\n" + feats;
    }
    if (containsAny(ql, ["status", "progress", "finished", "deployed", "ស្ថានភាព"])) {
      return lang === "km"
        ? "ស្ថានភាពបច្ចុប្បន្ននៃ **" + proj.name + "**៖ " + (proj.status || "")
        : "Current status of **" + proj.name + "**: " + (proj.status || "");
    }
    return (proj.summary && proj.summary[lang]) || proj.summary.en;
  }

  function answerFromKB(kb, query, uiLang, state) {
    var st = state || localState;
    var lang = detectReplyLang(query, uiLang);
    if (!kb) {
      var fallbackKey = classifyTopic(query) || "default";
      return { reply: T("chat.fb." + fallbackKey, FB_DEFAULTS[fallbackKey] || FB_DEFAULTS["default"]), lang: lang };
    }

    var q = (query || "").trim();
    var ql = q.toLowerCase();

    // 1. Strict guardrails: NEVER share phone numbers or fabricate unknown/private facts.
    if (containsAny(ql, ["phone", "phone number", "telephone", "mobile number", "លេខទូរស័ព្ទ", "ទូរស័ព្ទ"]) &&
        !containsAny(ql, ["mobile cafe"])) {
      st.lastTopic = { type: "section", id: "contact" };
      var phoneMsg = lang === "km"
        ? "ខ្ញុំមិនបង្ហាញលេខទូរស័ព្ទក្នុងការជជែកទេ។ អ្នកអាចទំនាក់ទំនង **Thea Kakda** តាមអ៊ីមែលដែលបានផ្ទៀងផ្ទាត់ `theakakda60@gmail.com` ឬប្រើទម្រង់ទំនាក់ទំនង (`#contact`)។"
        : "I do not expose phone numbers in chat responses. You can reach **Thea Kakda** via his verified email `theakakda60@gmail.com` or the on-page **Contact** form (`#contact`).";
      return { reply: phoneMsg, lang: lang };
    }

    if (containsAny(ql, ["salary", "gpa", "weather", "tokyo", "password", "api key", "secret", "married", "age", "ប្រាក់ខែ", "អាកាសធាតុ", "ពិន្ទុ gpa"])) {
      return { reply: kb.not_available[lang] || kb.not_available.en, lang: lang };
    }

    // 2. Explicit comparisons & specialized FAQs (ETEC vs JomNumTech, IT Support, programming languages, strengths).
    var mentionsEtec = containsAny(ql, ["etec"]);
    var mentionsJnt = containsAny(ql, ["jomnumtech", "jomnum tech"]);
    if ((mentionsEtec && mentionsJnt) || (containsAny(ql, ["difference", "separate", "distinction", "ខុសគ្នា", "បណ្ដុះបណ្ដាល"]) && (mentionsEtec || mentionsJnt || containsAny(ql, ["training", "school"])))) {
      st.lastTopic = { type: "section", id: "training" };
      var distFaq = (kb.faq || []).find(function (f) { return f.id === "training_distinction"; });
      if (distFaq) return { reply: distFaq[lang] || distFaq.en, lang: lang };
    }

    if (containsAny(ql, ["it support", "helpdesk", "support position", "support role", "ជំនួយ it"])) {
      st.lastTopic = { type: "section", id: "career_preferences" };
      return { reply: kb.career_preferences.it_support_fit[lang] || kb.career_preferences.it_support_fit.en, lang: lang };
    }

    if (containsAny(ql, ["programming language", "programming languages", "coding language", "ភាសាសរសេរកម្មវិធី", "ភាសាកម្មវិធី"])) {
      st.lastTopic = { type: "section", id: "skills" };
      var langFaq = (kb.faq || []).find(function (f) { return f.id === "languages_programming"; });
      if (langFaq) return { reply: langFaq[lang] || langFaq.en, lang: lang };
    }

    if (containsAny(ql, ["strongest", "best at", "strength", "specialty", "ខ្លាំង", "ជំនាញខ្លាំង"])) {
      st.lastTopic = { type: "section", id: "skills" };
      var strFaq = (kb.faq || []).find(function (f) { return f.id === "strongest_areas"; });
      if (strFaq) return { reply: strFaq[lang] || strFaq.en, lang: lang };
    }

    // 3. Specific Project match (updates lastTopic for follow-ups).
    var matchedProject = findProjectMatch(kb, ql);
    if (matchedProject) {
      st.lastTopic = { type: "project", id: matchedProject.id, item: matchedProject };
      var isTargeted = containsAny(ql, ["tech", "stack", "technologies", "role", "link", "demo", "repo", "status", "តួនាទី", "តំណ", "ស្ថានភាព"]);
      if (isTargeted && !containsAny(ql, ["explain", "tell me about", "what is", "ពន្យល់", "ប្រាប់អំពី"])) {
        return { reply: formatProjectFollowUp(matchedProject, ql, lang), lang: lang };
      }
      return { reply: matchedProject.summary[lang] || matchedProject.summary.en, lang: lang };
    }

    // 4. Follow-up resolution when no new entity was named.
    var isFollowUp = containsAny(ql, ["it", "that project", "this project", "that one", "more detail", "tell me more", "what stack", "tech stack", "what technologies", "what role", "your role", "what links", "demo link", "វា", "គម្រោងនោះ", "លម្អិត", "បន្ថែម", "តួនាទី", "តំណ", "ប្រើបច្ចេកវិទ្យា"]);
    if (isFollowUp && st.lastTopic && st.lastTopic.type === "project" && st.lastTopic.item) {
      return { reply: formatProjectFollowUp(st.lastTopic.item, ql, lang), lang: lang };
    }

    // 5. Individual Training & Education checks.
    if (mentionsEtec && kb.training) {
      st.lastTopic = { type: "section", id: "training" };
      var etec = kb.training.find(function (t) { return t.id === "etec"; });
      if (etec) return { reply: etec.summary[lang] || etec.summary.en, lang: lang };
    }
    if (mentionsJnt && kb.training) {
      st.lastTopic = { type: "section", id: "training" };
      var jnt = kb.training.find(function (t) { return t.id === "jomnumtech"; });
      if (jnt) return { reply: jnt.summary[lang] || jnt.summary.en, lang: lang };
    }
    if (containsAny(ql, ["education", "rupp", "university", "degree", "semester", "year 4", "high school", "study", "studying", "ការសិក្សា", "សាកលវិទ្យាល័យ", "រៀន", "ឆ្នាំទី"])) {
      st.lastTopic = { type: "section", id: "education" };
      var eduLines = (kb.education || []).map(function (e) { return "- " + (e.summary[lang] || e.summary.en); });
      var trLines = (kb.training || []).map(function (t) { return "- " + (t.summary[lang] || t.summary.en); });
      var hdrEdu = lang === "km" ? "**ការសិក្សាផ្លូវការ**៖\n" : "**Formal Education**:\n";
      var hdrTr = lang === "km" ? "\n\n**ការបណ្ដុះបណ្ដាលបច្ចេកទេស (ដាច់ដោយឡែកពីគ្នា)**៖\n" : "\n\n**Separate Technical Training**:\n";
      return { reply: hdrEdu + eduLines.join("\n") + hdrTr + trLines.join("\n"), lang: lang };
    }

    // 6. Broad sections (Profile, Skills, Projects overview, Certificates, Experience, Career/Freelance, Contact).
    if (containsAny(ql, ["who is", "who are you", "about thea", "about kakda", "introduce", "profile", "ជានរណា", "តើ thea", "តើ kakda", "អំពី kakda", "ប្រវត្តិ"])) {
      st.lastTopic = { type: "section", id: "profile" };
      return { reply: kb.profile.summary[lang] || kb.profile.summary.en, lang: lang };
    }

    if (containsAny(ql, ["project", "projects", "show me your work", "featured work", "portfolio project", "គម្រោង", "ស្នាដៃ"])) {
      st.lastTopic = { type: "section", id: "projects" };
      return { reply: kb.projects.overview[lang] || kb.projects.overview.en, lang: lang };
    }

    if (containsAny(ql, ["skill", "skills", "tech stack", "technologies", "tools", "framework", "ai tool", "database", "network", "frontend", "backend", "ui/ux", "ជំនាញ", "បច្ចេកវិទ្យា"])) {
      st.lastTopic = { type: "section", id: "skills" };
      return { reply: kb.skills.summary[lang] || kb.skills.summary.en, lang: lang };
    }

    if (containsAny(ql, (kb.certificates && kb.certificates.keywords) || [])) {
      st.lastTopic = { type: "section", id: "certificates" };
      return { reply: kb.certificates.summary[lang] || kb.certificates.summary.en, lang: lang };
    }

    if (containsAny(ql, (kb.experience && kb.experience.keywords) || [])) {
      st.lastTopic = { type: "section", id: "experience" };
      return { reply: kb.experience.summary[lang] || kb.experience.summary.en, lang: lang };
    }

    if (containsAny(ql, ["freelance", "hire", "available", "internship", "open to work", "ហ្វ្រីឡែន", "ជួល", "ទំនេរ"])) {
      st.lastTopic = { type: "section", id: "career_preferences" };
      return { reply: kb.career_preferences.freelance_summary[lang] || kb.career_preferences.freelance_summary.en, lang: lang };
    }

    if (containsAny(ql, (kb.contact && kb.contact.keywords) || [])) {
      st.lastTopic = { type: "section", id: "contact" };
      return { reply: kb.contact.summary[lang] || kb.contact.summary.en, lang: lang };
    }

    // 7. Greeting.
    if (/^(hi|hello|hey|soksabay|sousdey|សួស្ដី|សួស្តី)[!.?\s]*$/i.test(q)) {
      return { reply: T("chat.greet", "Hi! I'm Kakda's AI assistant. Ask me about his skills, projects, education, certificates, experience, or how to contact him."), lang: lang };
    }

    // 8. Honest gap response for unknown / out-of-scope questions.
    return { reply: (kb.not_available && (kb.not_available[lang] || kb.not_available.en)) || FB_DEFAULTS["default"], lang: lang };
  }

  function nowTime() {
    try { return new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }); }
    catch (e) { return ""; }
  }

  function esc(s) {
    return String(s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }

  // Safe limited Markdown on already-escaped text (bold, inline code, safe https/./# links, bullets).
  function renderRich(text) {
    var safe = esc(text);
    safe = safe.replace(/\[([^\]]+)\]\(((?:https:\/\/|\.\/|#)[^\s)]+)\)/g, function (_m, label, url) {
      var attrs = url.indexOf("https://") === 0 ? ' target="_blank" rel="noopener noreferrer"' : "";
      return '<a href="' + url + '" class="chat-link"' + attrs + ">" + label + "</a>";
    });
    safe = safe.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
    safe = safe.replace(/`([^`]+)`/g, "<code>$1</code>");
    var lines = safe.split(/\r?\n/);
    var html = "", inList = false;
    lines.forEach(function (ln) {
      var m = ln.match(/^\s*[-*]\s+(.*)$/);
      if (m) { if (!inList) { html += "<ul>"; inList = true; } html += "<li>" + m[1] + "</li>"; }
      else { if (inList) { html += "</ul>"; inList = false; } if (ln.trim()) html += "<div>" + ln + "</div>"; }
    });
    if (inList) html += "</ul>";
    return html;
  }

  // Expose testable pure helpers in non-DOM or test environments cleanly.
  window.__KAKDA_CHAT_HELPERS__ = {
    detectReplyLang: detectReplyLang,
    answerFromKB: answerFromKB,
    renderRich: renderRich
  };

  if (!toggle || !win || !body) return;

  function scrollDown() { body.scrollTop = body.scrollHeight; }

  function updateStatusLabel(mode) {
    localState.mode = mode || "online";
    if (!statusText) return;
    if (mode === "local") {
      statusText.setAttribute("data-i18n", "chat.status.local");
      statusText.textContent = T("chat.status.local", "Local Knowledge Mode");
    } else {
      statusText.setAttribute("data-i18n", "chat.status");
      statusText.textContent = T("chat.status", "Online & ready to chat");
    }
  }

  function pushHistory(role, text) {
    var clean = String(text || "").trim().slice(0, MAX_TURN_LEN);
    if (!clean) return;
    conversationHistory.push({ role: role, text: clean });
    while (conversationHistory.length > MAX_HISTORY_MSGS) {
      conversationHistory.shift();
    }
    var total = conversationHistory.reduce(function (acc, t) { return acc + t.text.length; }, 0);
    while (total > MAX_HISTORY_CHARS && conversationHistory.length > 2) {
      var removed = conversationHistory.shift();
      total -= removed ? removed.text.length : 0;
    }
  }

  function buildHistoryPayload() {
    return conversationHistory.map(function (t) { return { role: t.role, text: t.text }; });
  }

  function renderWelcome() {
    var wrap = document.createElement("div");
    wrap.className = "msg-row bot";
    var avatar = document.createElement("div");
    avatar.className = "avatar";
    avatar.innerHTML = '<i data-lucide="bot" style="width:18px;height:18px"></i>';
    var col = document.createElement("div");
    var b = document.createElement("div");
    b.className = "bubble-bot";
    b.setAttribute("data-i18n", "chat.greet");
    b.textContent = T("chat.greet", "Hi! I'm Kakda's AI assistant. Ask me about his skills, projects, education, certificates, experience, or how to contact him.");
    col.appendChild(b);
    wrap.appendChild(avatar);
    wrap.appendChild(col);
    body.appendChild(wrap);
    if (window.lucide) lucide.createIcons();
    scrollDown();
  }

  function addUser(text) {
    var row = document.createElement("div");
    row.className = "msg-row user";
    var b = document.createElement("div");
    b.className = "bubble-user";
    b.textContent = text;
    row.appendChild(b);
    body.appendChild(row);
    scrollDown();
  }

  function addBot(text, mode) {
    var sourceMode = mode === "local" ? "local" : "gemini";
    var wrap = document.createElement("div");
    wrap.className = "msg-row bot";
    var avatar = document.createElement("div");
    avatar.className = "avatar";
    avatar.innerHTML = '<i data-lucide="bot" style="width:18px;height:18px"></i>';
    var col = document.createElement("div");
    var b = document.createElement("div");
    b.className = "bubble-bot";
    b.innerHTML = renderRich(text);
    var meta = document.createElement("div");
    meta.className = "msg-meta";
    var badge = document.createElement("span");
    badge.className = "msg-mode " + (sourceMode === "local" ? "is-local" : "is-gemini");
    var badgeKey = sourceMode === "local" ? "chat.mode.local" : "chat.mode.gemini";
    badge.setAttribute("data-i18n", badgeKey);
    badge.textContent = T(badgeKey, sourceMode === "local" ? "Local Knowledge Mode" : "Gemini AI");
    var time = document.createElement("span");
    time.className = "msg-time";
    time.textContent = nowTime();
    var copy = document.createElement("button");
    copy.type = "button";
    copy.className = "msg-copy";
    copy.setAttribute("data-copy-btn", "1");
    copy.textContent = T("chat.copy", "Copy");
    copy.setAttribute("aria-label", T("chat.copy", "Copy"));
    copy.addEventListener("click", function () {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(text).then(function () {
          copy.textContent = T("chat.copied", "Copied");
          setTimeout(function () { copy.textContent = T("chat.copy", "Copy"); }, 1500);
        }).catch(function () {});
      }
    });
    meta.appendChild(badge);
    meta.appendChild(time);
    meta.appendChild(copy);
    col.appendChild(b);
    col.appendChild(meta);
    wrap.appendChild(avatar);
    wrap.appendChild(col);
    body.appendChild(wrap);
    if (window.lucide) lucide.createIcons();
    scrollDown();
  }

  var typingEl = null;
  function typing(on) {
    if (on && !typingEl) {
      typingEl = document.createElement("div");
      typingEl.className = "msg-row bot";
      typingEl.setAttribute("role", "status");
      typingEl.setAttribute("aria-live", "polite");
      typingEl.innerHTML = '<div class="avatar"><i data-lucide="bot" style="width:18px;height:18px"></i></div>' +
        '<div class="typing"><span></span><span></span><span></span></div>' +
        '<span class="sr-only">' + esc(T("chat.loading", "Preparing an answer...")) + "</span>";
      body.appendChild(typingEl);
      if (window.lucide) lucide.createIcons();
      scrollDown();
    } else if (!on && typingEl) { typingEl.remove(); typingEl = null; }
  }

  function addError(text, retry) {
    var wrap = document.createElement("div");
    wrap.className = "msg-row bot";
    wrap.setAttribute("role", "alert");
    var avatar = document.createElement("div");
    avatar.className = "avatar";
    avatar.innerHTML = '<i data-lucide="bot" style="width:18px;height:18px"></i>';
    var col = document.createElement("div");
    var b = document.createElement("div");
    b.className = "bubble-bot";
    b.textContent = text;
    var meta = document.createElement("div");
    meta.className = "msg-meta";
    var time = document.createElement("span");
    time.className = "msg-time";
    time.textContent = nowTime();
    var rbtn = document.createElement("button");
    rbtn.type = "button";
    rbtn.className = "msg-copy";
    var label = T("chat.retry", "Retry");
    rbtn.textContent = label;
    rbtn.setAttribute("aria-label", label);
    rbtn.addEventListener("click", function () { if (retry) retry(); });
    meta.appendChild(time);
    meta.appendChild(rbtn);
    col.appendChild(b);
    col.appendChild(meta);
    wrap.appendChild(avatar);
    wrap.appendChild(col);
    body.appendChild(wrap);
    if (window.lucide) lucide.createIcons();
    scrollDown();
  }

  function errorForStatus(status) {
    if (status === 429) return T("chat.rateLimited", "You're sending too many messages. Please wait a moment.");
    if (status === 400) return T("chat.error", "Please enter a valid message.");
    if (status === 503) return T("chat.notConfigured", "Gemini AI is unavailable; switched to Local Knowledge Mode.");
    if (status === 504) return T("chat.timeout", "The assistant took too long to answer. Please try again.");
    return T("chat.error", "Sorry, I couldn't get a response right now. Please try again.");
  }

  function shouldFallbackOnStatus(status) {
    // Never mask validation (400/413/422) or rate-limit (429) errors behind fallback.
    return status === 404 || status === 405 || status === 502 || status === 503 || status === 504;
  }

  function renderAnalytics() {
    if (!analyticsEl) return;
    var q = analyticsEl.querySelector("[data-analytics-questions]");
    var t = analyticsEl.querySelector("[data-analytics-topics]");
    if (q) q.textContent = String(analytics.questions);
    if (t) {
      var sorted = Object.keys(analytics.topics).sort(function (a, b) { return analytics.topics[b] - analytics.topics[a]; });
      t.textContent = sorted.length ? sorted.slice(0, 3).join(", ") : "—";
    }
  }

  function record(text) {
    analytics.questions += 1;
    var topic = classifyTopic(text);
    if (topic) analytics.topics[topic] = (analytics.topics[topic] || 0) + 1;
    renderAnalytics();
  }

  function replyLocally(text) {
    updateStatusLabel("local");
    return loadKB().then(function (kb) {
      var res = answerFromKB(kb, text, currentUiLang(), localState);
      addBot(res.reply, "local");
      pushHistory("user", text);
      pushHistory("assistant", res.reply);
    });
  }

  function ask(text) {
    text = (text || "").trim();
    if (!text) return;
    addUser(text);
    record(text);
    send(text);
  }

  function send(text) {
    typing(true);
    var historyPayload = buildHistoryPayload();
    var controller = ("AbortController" in window) ? new AbortController() : null;
    var timer = controller ? setTimeout(function () { controller.abort(); }, 22000) : null;

    fetch(CHAT_ENDPOINT, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        message: text,
        lang: currentUiLang(),
        history: historyPayload
      }),
      signal: controller ? controller.signal : undefined
    })
      .then(function (r) {
        return r.json().then(
          function (d) { return { httpOk: r.ok, status: r.status, d: d }; },
          function () { return { httpOk: r.ok, status: r.status, d: null }; }
        );
      })
      .then(function (res) {
        typing(false);
        if (res.httpOk && res.d && res.d.ok && res.d.reply) {
          updateStatusLabel("online");
          // Track project topic locally even in online mode for seamless handoff if backend drops later.
          if (kbCache) {
            var matchedProj = findProjectMatch(kbCache, text.toLowerCase());
            if (matchedProj) localState.lastTopic = { type: "project", id: matchedProj.id, item: matchedProj };
          }
          addBot(res.d.reply, "gemini");
          pushHistory("user", text);
          pushHistory("assistant", res.d.reply);
          return;
        }
        if (shouldFallbackOnStatus(res.status)) {
          replyLocally(text);
          return;
        }
        var serverErr = (res.d && res.d.error && res.status === 400) ? res.d.error : errorForStatus(res.status);
        addError(serverErr, function () { send(text); });
      })
      .catch(function () {
        typing(false);
        replyLocally(text);
      })
      .finally(function () { if (timer) clearTimeout(timer); });
  }

  window.sendQuickMessage = function (text) { ask(text); };

  // Bind localized suggestion buttons cleanly without hardcoded English payloads.
  document.querySelectorAll("[data-suggest-prompt]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      var promptKey = btn.getAttribute("data-suggest-prompt");
      var promptText = T(promptKey, btn.textContent || "");
      ask(promptText);
    });
  });

  if (form) form.addEventListener("submit", function (e) {
    e.preventDefault();
    var text = input.value.trim();
    if (!text) return;
    input.value = "";
    ask(text);
  });

  function open() {
    win.classList.add("open");
    win.setAttribute("aria-hidden", "false");
    toggle.setAttribute("aria-expanded", "true");
    if (icon) icon.setAttribute("data-lucide", "x");
    if (window.lucide) lucide.createIcons();
    loadKB();
    if (input) setTimeout(function () { input.focus(); }, 200);
  }
  function close() {
    win.classList.remove("open");
    win.setAttribute("aria-hidden", "true");
    toggle.setAttribute("aria-expanded", "false");
    if (icon) icon.setAttribute("data-lucide", "message-square");
    if (window.lucide) lucide.createIcons();
    toggle.focus();
  }
  toggle.addEventListener("click", function () {
    if (win.classList.contains("open")) close(); else open();
  });
  if (closeBtn) closeBtn.addEventListener("click", close);

  if (clearBtn) clearBtn.addEventListener("click", function () {
    body.innerHTML = "";
    conversationHistory = [];
    localState.lastTopic = null;
    analytics = { questions: 0, topics: {} };
    renderAnalytics();
    renderWelcome();
  });

  // Preserve conversation DOM & history across language switches; update copy button text only.
  window.addEventListener("langchange", function () {
    body.querySelectorAll("[data-copy-btn]").forEach(function (btn) {
      btn.textContent = T("chat.copy", "Copy");
      btn.setAttribute("aria-label", T("chat.copy", "Copy"));
    });
    updateStatusLabel(localState.mode);
  });

  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape" && win.classList.contains("open")) close();
  });

  document.querySelectorAll("[data-open-chat]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      if (!win.classList.contains("open")) open();
      else win.scrollIntoView({ behavior: reduceScroll(), block: "end" });
    });
  });
  function reduceScroll() { return (window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches) ? "auto" : "smooth"; }

  loadKB();
  renderAnalytics();
})();
