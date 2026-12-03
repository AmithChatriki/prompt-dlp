// Browser port of src/prompt_dlp/engine. Kept in step with the Python by
// tests/test_browser_parity.py, which runs both over the full evaluation set.
// Section order and names follow the Python modules.
(function (root) {
  "use strict";

  // checksums.py
  const VERHOEFF_D = [
    [0, 1, 2, 3, 4, 5, 6, 7, 8, 9], [1, 2, 3, 4, 0, 6, 7, 8, 9, 5], [2, 3, 4, 0, 1, 7, 8, 9, 5, 6],
    [3, 4, 0, 1, 2, 8, 9, 5, 6, 7], [4, 0, 1, 2, 3, 9, 5, 6, 7, 8], [5, 9, 8, 7, 6, 0, 4, 3, 2, 1],
    [6, 5, 9, 8, 7, 1, 0, 4, 3, 2], [7, 6, 5, 9, 8, 2, 1, 0, 4, 3], [8, 7, 6, 5, 9, 3, 2, 1, 0, 4],
    [9, 8, 7, 6, 5, 4, 3, 2, 1, 0],
  ];
  const VERHOEFF_P = [
    [0, 1, 2, 3, 4, 5, 6, 7, 8, 9], [1, 5, 7, 6, 2, 8, 3, 0, 9, 4], [5, 8, 0, 3, 7, 9, 6, 1, 4, 2],
    [8, 9, 1, 6, 0, 4, 3, 5, 2, 7], [9, 4, 5, 3, 1, 2, 6, 8, 7, 0], [4, 2, 8, 6, 5, 7, 3, 9, 0, 1],
    [2, 7, 9, 3, 8, 0, 6, 4, 1, 5], [7, 0, 4, 6, 9, 1, 3, 2, 5, 8],
  ];
  const BASE36 = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ";

  function luhnValid(d) {
    let total = 0;
    for (let i = 0; i < d.length; i++) {
      let n = +d[d.length - 1 - i];
      if (i % 2 === 1) n = n > 4 ? n * 2 - 9 : n * 2;
      total += n;
    }
    return total % 10 === 0;
  }

  function verhoeffValid(d) {
    let c = 0;
    for (let i = 0; i < d.length; i++) c = VERHOEFF_D[c][VERHOEFF_P[i % 8][+d[d.length - 1 - i]]];
    return c === 0;
  }

  function gstinCheckChar(first14) {
    let total = 0;
    for (let i = 0; i < first14.length; i++) {
      const product = BASE36.indexOf(first14[i]) * (i % 2 ? 2 : 1);
      total += Math.floor(product / 36) + (product % 36);
    }
    return BASE36[(36 - (total % 36)) % 36];
  }

  const gstinValid = (g) => g[g.length - 1] === gstinCheckChar(g.slice(0, 14));

  function isbn13Valid(d) {
    if (d.length !== 13) return false;
    let total = 0;
    for (let i = 0; i < 13; i++) total += +d[i] * (i % 2 ? 3 : 1);
    return total % 10 === 0;
  }

  // known_public.py
  const AWS_DOC_EXAMPLES = new Set(["AKIAIOSFODNN7EXAMPLE", "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY"]);
  const TEST_CARDS = new Set([
    "4242424242424242", "4111111111111111", "4012888888881881", "4000056655665556", "5555555555554444",
    "5105105105105100", "2223003122003222", "378282246310005", "371449635398431", "6011111111111117",
    "6011000990139424", "3056930009020004", "36227206271667", "3566002020360505",
  ]);
  const FORGE_REMOTES = ["git@github.com", "git@gitlab.com", "git@bitbucket.org", "git@ssh.dev.azure.com"];
  const UPI_HANDLES = new Set(
    ("abcdicici abfspay apl axisb axl fkaxis goaxb ibl icici idfcbank ikwik jupiteraxis naviaxis niyoicici " +
      "okaxis okhdfcbank okicici oksbi paytm pingpay ptaxis pthdfc ptsbi ptyes rapl shriramhdfcbank sliceaxis " +
      "tapicici timecosmos waaxis wahdfcbank waicici wasbi yapl ybl yesg upi sbi hdfcbank axisbank kotak kmbl " +
      "pnb barodampay unionbank cnrb federal indus aubank yesbank idbi airtel jio freecharge fbl").split(" ")
  );

  // normalize.py
  const INVISIBLE = new Set(["\u200b", "\u200c", "\u200d", "\u2060", "\ufeff", "\u00ad"]);
  const BREAK = /[ \t]*\r?\n[ \t]*/g;

  function fold(text, joinBreaks) {
    const dropped = new Set();
    if (joinBreaks) {
      for (const m of text.matchAll(BREAK)) {
        for (let i = m.index; i < m.index + m[0].length; i++) dropped.add(i);
      }
    }
    let out = "";
    const origin = [];
    let i = 0;
    for (const ch of text) {
      if (!INVISIBLE.has(ch) && !dropped.has(i)) {
        const folded = ch.normalize("NFKC");
        out += folded;
        for (let k = 0; k < folded.length; k++) origin.push(i);
      }
      i += ch.length;
    }
    return {
      text: out,
      originalSpan(start, end) {
        const last = origin[end - 1];
        return [origin[start], last + (text.codePointAt(last) > 0xffff ? 2 : 1)];
      },
    };
  }

  // patterns.py
  const digitsOf = (s) => s.replace(/\D/g, "");
  const precededBy = (text, start, words, reach = 40) => words.test(text.slice(Math.max(0, start - reach), start));
  const hasLower = (s) => /\p{Ll}/u.test(s);
  const hasUpper = (s) => /\p{Lu}/u.test(s);
  const hasDigit = (s) => /\p{Nd}/u.test(s);

  function entropy(s) {
    const counts = new Map();
    for (const c of s) counts.set(c, (counts.get(c) || 0) + 1);
    const n = [...s].length;
    let h = 0;
    for (const c of counts.values()) h -= (c / n) * Math.log2(c / n);
    return h;
  }

  const UPI_WORDS = /\b(?:upi|vpa)/i;
  const AWS_SECRET_WORDS = /aws|secret/i;
  const PHONE_WORDS = /phone|mobile|\bmob\b|\bcell|contact|whats\s?app|\btel\b|\bph\b|\bcall/i;
  const REFERENCE_WORDS =
    /(?<![a-z])(?:invoice|inv|order|pnr|ref|reference|txn|transaction|ticket|booking|account|acct|a\/c|id|no)(?![a-z])|#/i;
  const PAN_CORE = "[A-Z]{3}[PCHFATBLJG][A-Z]\\d{4}[A-Z]";

  const PATTERNS = [
    ["PRIVATE_KEY", /-----BEGIN (?:[A-Z]+ )*PRIVATE KEY-----.+?-----END (?:[A-Z]+ )*PRIVATE KEY-----/gs],
    ["JWT", /eyJ[\w-]+\.eyJ[\w-]+\.[\w-]+/g],
    ["ANTHROPIC_KEY", /sk-ant-[\w-]{20,}/g],
    ["OPENAI_KEY", /sk-(?!ant-)(?:proj-)?[\w-]{20,}/g],
    ["GITHUB_TOKEN", /(?<![\w])(?:gh[pousr]_[A-Za-z0-9]{36}|github_pat_\w{80,})(?![\w])/g],
    ["SLACK_TOKEN", /(?<![\w])xox[abposr]-[A-Za-z0-9-]{10,}/g],
    ["CONN_STRING", /(?<![\w+.-])[a-z][a-z0-9+.-]{1,20}:\/\/[^\s:/@"'`]+:[^\s@/"'`]+@[^\s/"'`,]+(?:\/[^\s"'`,]*)?/g],
    ["AWS_SECRET", /(?<![A-Za-z0-9/+])[A-Za-z0-9/+]{40}(?![A-Za-z0-9/+=])/g, (v, text, start) => {
      if (!(hasLower(v) && hasUpper(v) && hasDigit(v)) || AWS_DOC_EXAMPLES.has(v)) return false;
      return precededBy(text, start, AWS_SECRET_WORDS, 60) || entropy(v) >= 4.4;
    }],
    ["AWS_KEY", /(?<![A-Z0-9])(?:AKIA|ASIA)[A-Z0-9]{16}(?![A-Z0-9])/g, (v) => !AWS_DOC_EXAMPLES.has(v)],
    ["GSTIN", new RegExp(`(?<![A-Z0-9])\\d{2}${PAN_CORE}[1-9A-Z]Z[0-9A-Z](?![A-Z0-9])`, "gi"), (v) => gstinValid(v.toUpperCase())],
    ["PAN", new RegExp(`(?<![A-Z0-9])${PAN_CORE}(?![A-Z0-9])`, "gi")],
    ["IFSC", /(?<![A-Z0-9])[A-Z]{4}0[A-Z0-9]{6}(?![A-Z0-9])/gi],
    ["EMAIL", /(?<![\w.+-])[\w.+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.(?:[a-z]{2,}|[A-Z]{2,})(?![\w])/g,
      (v) => !FORGE_REMOTES.some((r) => v.toLowerCase().startsWith(r))],
    ["UPI_ID", /(?<![\w.-])[\w.-]{2,}@[A-Za-z]{2,}(?![\w]|\.\w)/g,
      (v, text, start) => UPI_HANDLES.has(v.slice(v.lastIndexOf("@") + 1).toLowerCase()) || precededBy(text, start, UPI_WORDS)],
    ["AADHAAR", /(?<![\w])[2-9]\d{3}[ -]?\d{4}[ -]?\d{4}(?![\w])/g, (v) => verhoeffValid(digitsOf(v))],
    ["CARD", /(?<![\w])(?:\d{13,19}|\d{4}([ -])\d{4}\1\d{4}\1\d{1,7}|\d{4}([ -])\d{6}\2\d{4,5})(?![\w])/g, (v) => {
      const d = digitsOf(v);
      return d.length >= 13 && d.length <= 19 && luhnValid(d) && !TEST_CARDS.has(d);
    }],
    ["PHONE_IN", /(?<![\w+])(?:\+91[ -]?|0)?[6-9]\d{4}[ -]?\d{5}(?![\w])/g, (v, text, start) => {
      if (v.startsWith("+91") || v.startsWith("0") || v.includes(" ") || v.includes("-") || precededBy(text, start, PHONE_WORDS)) return true;
      return !precededBy(text, start, REFERENCE_WORDS, 20);
    }],
  ];

  function* findPatterns(text) {
    for (const [entity, re, validate] of PATTERNS) {
      for (const m of text.matchAll(re)) {
        if (!validate || validate(m[0], text, m.index)) yield [m.index, m.index + m[0].length, entity];
      }
    }
  }

  // regroup.py
  const GROUP = /[A-Za-z0-9]{1,6}(?![A-Za-z0-9])/g;
  const SEPARATOR = /^(?: ?[-.] ?| )$/;
  const isAlnum = (ch) => /[\p{L}\p{N}]/u.test(ch);
  const PAN_FULL = new RegExp(`^${PAN_CORE}$`);
  const FORMATS = [
    ["AADHAAR", /^[2-9]\d{11}$/, verhoeffValid],
    ["CARD", /^\d{13,19}$/, (v) => luhnValid(v) && !TEST_CARDS.has(v) && !isIsbn(v)],
    ["GSTIN", new RegExp(`^\\d{2}${PAN_CORE}[1-9A-Z]Z[0-9A-Z]$`), gstinValid],
    ["PAN", PAN_FULL, null],
    ["IFSC", /^[A-Z]{4}0[A-Z0-9]{6}$/, null],
    ["PHONE_IN", /^(?:0|91)[6-9]\d{9}$/, null],
  ];
  const isIsbn = (v) => (v.startsWith("978") || v.startsWith("979")) && isbn13Valid(v);

  function identify(value) {
    for (const [entity, fmt, check] of FORMATS) {
      if (fmt.test(value) && (!check || check(value))) return entity;
    }
    return null;
  }

  function* runs(text) {
    const groups = [];
    for (const m of text.matchAll(GROUP)) {
      if (m.index === 0 || !isAlnum(text[m.index - 1])) groups.push([m.index, m.index + m[0].length]);
    }
    let i = 0;
    while (i < groups.length - 1) {
      const sep = text.slice(groups[i][1], groups[i + 1][0]);
      if (!SEPARATOR.test(sep)) { i++; continue; }
      let j = i + 1;
      while (j + 1 < groups.length && text.slice(groups[j][1], groups[j + 1][0]) === sep) j++;
      if (j - i >= 2) yield [groups.slice(i, j + 1), sep];
      i = j;
    }
  }

  function* stretches(run) {
    for (let i = 0; i < run.length; i++) {
      let length = 0;
      for (let j = i + 1; j <= run.length; j++) {
        length += run[j - 1][1] - run[j - 1][0];
        if (length > 19) break;
        if (j - i >= 2) yield [i, j];
      }
    }
  }

  function* findRegrouped(text) {
    for (const [run, sep] of runs(text)) {
      const spans = sep === " " ? stretches(run) : [[0, run.length]];
      let best = null;
      for (const [i, j] of spans) {
        const value = run.slice(i, j).map(([a, b]) => text.slice(a, b)).join("").toUpperCase();
        const entity = identify(value);
        const start = run[i][0], end = run[j - 1][1];
        if (entity && (best === null || end - start > best[1] - best[0])) best = [start, end, entity];
      }
      if (best) yield best;
    }
  }

  // credentials.py
  const KEYWORD = /(?:pass(?:word|wd|phrase)?|pwd|secret|token|api[_-]?key)[\w.-]*/gi;
  const TOKEN = /[^\s"'`,|;=:][^\s"'`,|;]*/g;

  function looksGenerated(v) {
    if ([...v].length < 8) return false;
    const classes = [hasLower(v), hasUpper(v), hasDigit(v), /[^\p{L}\p{N}]/u.test(v)].filter(Boolean).length;
    return classes >= 3 || (classes === 2 && [...v].length >= 12);
  }

  function* findCredentials(text) {
    for (const kw of text.matchAll(KEYWORD)) {
      const kwEnd = kw.index + kw[0].length;
      const lineEnd = text.indexOf("\n", kwEnd);
      const windowEnd = Math.min(kwEnd + 60, lineEnd === -1 ? text.length : lineEnd);
      for (const tok of text.slice(kwEnd, windowEnd).matchAll(TOKEN)) {
        const value = tok[0].replace(/\.+$/, "");
        if (looksGenerated(value)) {
          yield [kwEnd + tok.index, kwEnd + tok.index + value.length, "GENERIC_SECRET"];
          break;
        }
      }
    }
  }

  // personal.py
  const PIN = /(?<=[A-Za-z])[ -]([1-9]\d{2} ?\d{3})(?![\w])/g;
  const SEP = `\\s*["']?\\s*(?:[:=|\\t,]\\s*["']?\\s*)?`;
  const LEAD_IN = `(?:\\s+[a-z]+){0,5}?\\s+(?:is|as)\\s+`;
  const ADDRESS_CUE = new RegExp(`(?<![a-z])address(?:${LEAD_IN}|${SEP})`, "gi");
  const HOUSE = new RegExp(
    "(?:h\\.?\\s?no\\.?|house\\s+no\\.?|flat(?:\\s+no\\.?)?|plot(?:\\s+no\\.?)?|door\\s+no\\.?|#)\\s*\\d" +
      "|(?<![\\w/:.-])\\d{1,4}(?:/\\d{1,4})?(?=,|[ \\t]*$|[ \\t]+[A-Z][a-z])",
    "im"
  );
  const MARKER = /^(?:h\.?\s?no|house|flat|plot|door|#)/i;
  const OTHER_RECORD = /^\s*(?:\[?\d{4}-\d{2}-\d{2}|["']?[\w-]+["']?\s*[:=]\s|[\w-]+[,\t]|\|)/;

  // Python's str.rfind(sub, 0, end): last index of sub that lies wholly before end.
  const rfind = (text, sub, end) => (end <= 0 ? -1 : text.lastIndexOf(sub, end - 1));

  function addressStart(text, pinAt) {
    let lineStart = rfind(text, "\n", pinAt) + 1;
    let lineEnd = pinAt;
    let start = null;
    for (let depth = 0; depth <= 3; depth++) {
      const line = text.slice(lineStart, lineEnd);
      const cues = [...line.matchAll(ADDRESS_CUE)];
      if (cues.length) {
        const last = cues[cues.length - 1];
        return lineStart + last.index + last[0].length;
      }
      if (depth > 0 && OTHER_RECORD.test(line)) break;
      const house = HOUSE.exec(line);
      if (house) {
        start = lineStart + house.index;
        if (MARKER.test(house[0])) break;
      }
      if (lineStart === 0) break;
      lineEnd = lineStart - 1;
      lineStart = rfind(text, "\n", lineEnd) + 1;
    }
    return start;
  }

  function* findAddresses(text) {
    for (const m of text.matchAll(PIN)) {
      const pinAt = m.index + 1;
      const start = addressStart(text, pinAt);
      if (start !== null) yield [start, m.index + m[0].length, "ADDRESS_IN"];
    }
  }

  const NAME_CUE = new RegExp(
    "(?<![a-z])(?:customer|client|patient|applicant|account[\\s_-]?holder|holder|nominee|" +
      "contact|full|first|last|user|employee|guardian|father'?s?|mother'?s?)[\\s_-]*name" +
      `(?:${LEAD_IN}|${SEP})` +
      "|(?<![a-z])(?:mr|mrs|ms|dr|shri|smt|kumari)\\.?[ \\t]+|(?<![a-z])dear[ \\t]+",
    "gi"
  );
  const NAME = /(?:[A-Z]\.[ \t]*){1,3}[A-Z][a-z]+(?:[ \t]+[A-Z][a-z]+){0,2}|[A-Z][a-z]+(?:[ \t]+(?:[A-Z]\.|[A-Z][a-z]+)){1,3}/y;

  function* findNames(text) {
    for (const cue of text.matchAll(NAME_CUE)) {
      NAME.lastIndex = cue.index + cue[0].length;
      const m = NAME.exec(text);
      if (m) yield [m.index, m.index + m[0].length, "PERSON"];
    }
  }

  // scan.py
  const FINDERS = [findPatterns, findRegrouped, findCredentials, findAddresses, findNames];
  const NEW_FIELD = /\[?\d{4}-\d{2}-\d{2}|["'][\w.-]+["']\s*:|[A-Za-z_][\w.-]*\s*(?:=(?=[^\s=])|:\s|[,\t])|[A-Z][a-z]+ [a-z]|#\s|\/\/|\|/y;
  let fullWidth = "";
  for (let c = 0xff01; c < 0xff5f; c++) fullWidth += String.fromCharCode(c);
  const VALUE_CHARS = new Set(
    "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/=_-.@#$%^&*!:" + fullWidth
  );

  function match(folded) {
    const found = [];
    for (const find of FINDERS) {
      for (const [start, end, entity] of find(folded.text)) {
        const [s, e] = folded.originalSpan(start, end);
        found.push({ start: s, end: e, entity });
      }
    }
    return found;
  }

  function matchAcrossBreaks(text) {
    const found = [];
    for (const m of text.matchAll(BREAK)) {
      const mStart = m.index, mEnd = m.index + m[0].length;
      NEW_FIELD.lastIndex = mEnd;
      if (NEW_FIELD.test(text)) continue;
      if (mStart === 0 || mEnd === text.length) continue;
      if (!VALUE_CHARS.has(text[mStart - 1]) || !VALUE_CHARS.has(text[mEnd])) continue;
      const lo = rfind(text, "\n", mStart) + 1;
      let hi = text.indexOf("\n", mEnd);
      if (hi === -1) hi = text.length;
      for (const f of match(fold(text.slice(lo, hi), true))) {
        if (f.start < mStart - lo && f.end > mEnd - lo) found.push({ start: f.start + lo, end: f.end + lo, entity: f.entity });
      }
    }
    return found;
  }

  function resolveOverlaps(candidates) {
    const byLength = [...candidates].sort((a, b) => (b.end - b.start) - (a.end - a.start) || a.start - b.start);
    const kept = [];
    for (const f of byLength) {
      if (kept.every((k) => f.end <= k.start || f.start >= k.end)) kept.push(f);
    }
    return kept.sort((a, b) => a.start - b.start || a.end - b.end || (a.entity < b.entity ? -1 : a.entity > b.entity ? 1 : 0));
  }

  function scan(text) {
    return resolveOverlaps([...match(fold(text, false)), ...matchAcrossBreaks(text)]);
  }

  // placeholders.py
  const SECRET_ENTITIES = new Set([
    "AWS_KEY", "AWS_SECRET", "ANTHROPIC_KEY", "OPENAI_KEY", "GITHUB_TOKEN", "SLACK_TOKEN",
    "PRIVATE_KEY", "JWT", "CONN_STRING", "GENERIC_SECRET",
  ]);
  const PLACEHOLDER = /<([A-Z_]+_\d+)>/g;

  class PlaceholderMap {
    constructor(ttlSeconds = 1800, clock = () => performance.now() / 1000) {
      this.ttl = ttlSeconds;
      this.clock = clock;
      this.byLabel = new Map();
      this.byValue = new Map();
      this.counters = new Map();
    }

    redact(text, findings) {
      this.expire();
      let out = "", cursor = 0;
      for (const f of [...findings].sort((a, b) => a.start - b.start)) {
        out += text.slice(cursor, f.start) + `<${this.labelFor(f.entity, text.slice(f.start, f.end))}>`;
        cursor = f.end;
      }
      return out + text.slice(cursor);
    }

    restore(text, includeSecrets = false) {
      this.expire();
      return text.replace(PLACEHOLDER, (whole, label) => {
        const entry = this.byLabel.get(label);
        if (!entry || (SECRET_ENTITIES.has(entry.entity) && !includeSecrets)) return whole;
        return entry.value;
      });
    }

    labelFor(entity, value) {
      const expiresAt = this.clock() + this.ttl;
      const key = entity + "\u0000" + value;
      let label = this.byValue.get(key);
      if (label === undefined) {
        const n = (this.counters.get(entity) || 0) + 1;
        this.counters.set(entity, n);
        label = `${entity}_${n}`;
        this.byValue.set(key, label);
      }
      this.byLabel.set(label, { entity, value, expiresAt });
      return label;
    }

    expire() {
      const now = this.clock();
      for (const [label, e] of this.byLabel) {
        if (e.expiresAt <= now) {
          this.byLabel.delete(label);
          this.byValue.delete(e.entity + "\u0000" + e.value);
        }
      }
    }
  }

  const api = { scan, PlaceholderMap, SECRET_ENTITIES };
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.PromptDLP = api;
})(typeof globalThis !== "undefined" ? globalThis : this);
