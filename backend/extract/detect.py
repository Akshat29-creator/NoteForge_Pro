"""Deterministic language, subject, and CS-domain auto-detection."""

from __future__ import annotations

import re

DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")

HINGLISH_MARKERS = {
    "kya", "hai", "hain", "kaise", "aur", "nahi", "karo", "samjhao", "isme",
    "matlab", "bhi", "liye", "hota", "hoti", "karke", "wala", "wali", "bahut",
    "thoda", "dekho", "yeh", "woh", "iska", "unka", "padhna", "samajh",
}

DOMAIN_KEYWORDS: dict[str, list[str]] = {
    "dsa": [
        "binary search", "linked list", "dynamic programming", "dijkstra", "bfs", "dfs",
        "two pointer", "sliding window", "monotonic stack", "heap", "trie", "segment tree",
        "time complexity", "big-o", "o(log n)", "o(n)", "backtracking", "greedy", "kadane",
        "topological sort", "union find", "disjoint set", "leetcode", "recursion", "sorting",
    ],
    "aiml": [
        "gradient descent", "backpropagation", "neural network", "transformer", "attention",
        "loss function", "overfitting", "regularization", "scikit-learn", "pytorch", "cnn",
        "rnn", "lstm", "random forest", "xgboost", "hyperparameter", "epoch", "learning rate",
        "cross-entropy", "logistic regression", "svm", "clustering", "k-means", "pca", "auc",
    ],
    "hld": [
        "system design", "load balancer", "rate limiter", "sharding", "replication", "cdn",
        "caching", "redis", "kafka", "message queue", "microservices", "cap theorem", "pacelc",
        "throughput", "qps", "latency", "back-of-envelope", "high availability", "consistent hashing",
        "url shortener", "news feed", "horizontal scaling", "database partitioning",
    ],
    "lld": [
        "class diagram", "design pattern", "solid principle", "singleton", "factory pattern",
        "observer pattern", "strategy pattern", "decorator pattern", "adapter pattern",
        "interface", "polymorphism", "encapsulation", "composition", "uml", "parking lot",
        "elevator system", "low-level design", "oop",
    ],
    "core_cs": [
        "operating system", "deadlock", "semaphore", "mutex", "paging", "virtual memory",
        "scheduling", "process", "thread", "dbms", "acid", "normalization", "b+ tree",
        "transaction", "serializability", "tcp", "udp", "http", "osi model", "dns", "routing",
        "compiler", "lexical", "parser", "automata", "turing machine", "pipeline hazard",
        "cache coherence", "cpu register", "discrete math", "graph theory",
    ],
    "sql": [
        "select ", "group by", "having ", "inner join", "left join", "window function",
        "cte", "row_number", "rank()", "index scan", "explain analyze", "postgres", "mysql",
        "foreign key", "primary key", "sql query",
    ],
    "web_backend": [
        "fastapi", "express", "django", "rest api", "graphql", "websocket", "jwt", "oauth",
        "cors", "middleware", "react", "tailwind", "nextjs", "ssr", "hydration", "cookie",
    ],
    "devops_cloud": [
        "docker", "kubernetes", "ci/cd", "github actions", "terraform", "aws", "gcp",
        "azure", "nginx", "helm", "prometheus", "grafana", "git rebase", "dockerfile",
    ],
    "cybersecurity": [
        "xss", "sql injection", "csrf", "encryption", "tls", "rsa", "aes", "hashing",
        "bcrypt", "firewall", "zero trust", "penetration", "vulnerability", "owasp",
    ],
    "math_ml": [
        "eigenvalue", "eigenvector", "svd", "matrix", "determinant", "bayes theorem",
        "covariance", "jacobian", "hessian", "partial derivative", "probability distribution",
        "expectation", "variance", "gradient vector", "linear algebra", "kl divergence",
    ],
    "prog_lang": [
        "python", "c++", "java", "javascript", "typescript", "rust", "golang", "pointer",
        "memory management", "garbage collection", "async/await", "decorator", "generics",
    ],
}

GENERAL_SUBJECTS: dict[str, list[str]] = {
    "physics": ["velocity", "acceleration", "quantum", "thermodynamics", "magnetic", "voltage", "newton", "entropy"],
    "biology": ["mitosis", "meiosis", "cell membrane", "dna", "rna", "enzyme", "photosynthesis", "protein"],
    "chemistry": ["molecule", "molarity", "oxidation", "covalent", "catalyst", "reaction rate", "ph "],
    "history": ["century", "treaty", "empire", "revolution", "dynasty", "colonial", "world war"],
    "business": ["revenue", "margin", "stakeholder", "marketing", "strategy", "kpi", "roi", "ebitda"],
    "law": ["statute", "jurisdiction", "plaintiff", "defendant", "constitutional", "tort", "contract"],
}


def detect_language(text: str) -> str:
    """Detect English, Hindi (Devanagari), or Hinglish."""
    if not text or not text.strip():
        return "en"
    devanagari_chars = len(DEVANAGARI_RE.findall(text))
    alpha_chars = sum(1 for c in text if c.isalpha())
    if alpha_chars > 0 and devanagari_chars / max(1, len(text)) > 0.08:
        return "hi"
    words = re.findall(r"[a-zA-Z]+", text.lower())
    if len(words) >= 8:
        hits = sum(1 for w in words if w in HINGLISH_MARKERS)
        if hits >= 2 and hits / len(words) >= 0.06:
            return "hinglish"
    return "en"


def detect_domain(text: str, filename: str = "") -> tuple[str, str]:
    """Return (subject_category, cs_domain_or_general)."""
    blob = f"{filename}\n{text[:12000]}".lower()
    best_cs = ("", 0)
    for dom, kws in DOMAIN_KEYWORDS.items():
        score = sum(1 for kw in kws if kw in blob)
        if score > best_cs[1]:
            best_cs = (dom, score)
    if best_cs[1] >= 2:
        return ("computer_science", best_cs[0])
    # Single strong filename hint
    fn_low = filename.lower()
    if fn_low.endswith((".py", ".cpp", ".java", ".ts", ".js", ".go", ".rs", ".sql")):
        return ("computer_science", "sql" if fn_low.endswith(".sql") else "prog_lang")
    for subj, kws in GENERAL_SUBJECTS.items():
        score = sum(1 for kw in kws if kw in blob)
        if score >= 2:
            return (subj, "general")
    if best_cs[1] == 1:
        return ("computer_science", best_cs[0])
    return ("general", "general")


def detect_mode_intent(text: str) -> str | None:
    """Return 'cs_concept_explainer' for conceptual 'X vs Y' / 'what is X' prompts, or 'cs_hld' for 'design ...' prompts."""
    t = (text or "").strip().lower()
    if not t:
        return None
    if re.search(r"^\s*(?:design|architect|build\s+(?:a|an)\s+(?:scalable|distributed)|hld\s+(?:for|of)|system\s+design\s+(?:for|of))\b", t):
        return "cs_hld"
    if re.search(r"\b(?:vs\.?|versus|difference\s+between|what\s+is|what\s+are|explain|how\s+does|compare)\b", t) and not re.search(r"\bdesign\s+(?:a|an)\b", t):
        return "cs_concept_explainer"
    return None


def estimate_tokens(text: str) -> int:
    """Fast deterministic token estimate (~4 chars/token, Devanagari denser)."""
    if not text:
        return 0
    dev = len(DEVANAGARI_RE.findall(text))
    base = max(1, len(text) // 4)
    return base + (dev // 2)
