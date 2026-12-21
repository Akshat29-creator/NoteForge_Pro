"""Extend evals/golden/ from 24 to 40 golden cases for Phase 0 baseline."""

from __future__ import annotations

from pathlib import Path

import yaml

GOLDEN = Path(__file__).resolve().parent / "golden"

LONG_30P_DIST = "\n\n".join(
    f"## Page {i}: Distributed Systems Module {i}\n"
    f"Module {i} covers consensus, replication factor RF=3, quorum W+R>N, heartbeat timeout {100 + i * 5}ms, "
    f"leader election term {i}, WAL checkpointing, and partition recovery without split-brain writes."
    for i in range(1, 31)
)

LONG_30P_ML = "\n\n".join(
    f"## Page {i}: Machine Learning Curriculum Lecture {i}\n"
    f"Lecture {i} covers feature scaling, regularization coefficient lambda={0.01 * i:.2f}, "
    f"mini-batch size {32 if i % 2 else 64}, validation loss monitoring, gradient clipping, "
    f"and bias-variance diagnostics on stratified k-fold splits."
    for i in range(1, 31)
)

NEW_CASES: list[tuple[str, dict]] = [
    (
        "mml_01_eigenvalues_pca.yaml",
        {
            "id": "mml_01_eigenvalues_pca",
            "category": "math_ml",
            "mode_id": "cs_math_ml",
            "target_pages": 2,
            "title": "Eigenvalues and PCA",
            "source_text": (
                "Principal Component Analysis (PCA) centers matrix X by subtracting column mean mu, "
                "computes covariance matrix C = (1/(n-1)) X^T X, and finds eigenvectors satisfying C v = lambda v. "
                "Equation:\n$$C v = \\lambda v$$\n"
                "Explained variance ratio of component k is lambda_k / sum(lambda). "
                "Keep the top k eigenvectors to project X into k dimensions while maximizing retained variance."
            ),
            "expected_sections": ["Intuition", "Formulas", "Algorithm", "Pitfalls"],
            "expected_terms": ["covariance", "eigenvector", "variance", "centered"],
            "expect_code": False,
            "expect_mermaid": False,
            "expect_katex": True,
            "retrieval_queries": [{"query": "What is explained variance ratio?", "must_contain": "lambda"}],
        },
    ),
    (
        "mml_02_bayes_theorem.yaml",
        {
            "id": "mml_02_bayes_theorem",
            "category": "math_ml",
            "mode_id": "cs_math_ml",
            "target_pages": 2,
            "title": "Bayes Theorem and Naive Bayes",
            "source_text": (
                "Bayes theorem updates prior belief P(A) after observing evidence B:\n"
                "$$P(A \\mid B) = \\frac{P(B \\mid A) P(A)}{P(B)}$$\n"
                "Naive Bayes assumes conditional independence across features given the class label y. "
                "Laplace smoothing adds alpha=1 to avoid zero probabilities for unseen words."
            ),
            "expected_sections": ["Intuition", "Formulas", "Example", "Pitfalls"],
            "expected_terms": ["prior", "posterior", "independence", "Laplace"],
            "expect_code": False,
            "expect_mermaid": False,
            "expect_katex": True,
            "retrieval_queries": [{"query": "Why use Laplace smoothing?", "must_contain": "zero"}],
        },
    ),
    (
        "sql_01_window_functions.yaml",
        {
            "id": "sql_01_window_functions",
            "category": "sql",
            "mode_id": "cs_sql",
            "target_pages": 2,
            "title": "SQL Window Functions",
            "source_text": (
                "Window functions compute aggregates across related rows without collapsing the result set like GROUP BY. "
                "Dialect: PostgreSQL. Table: sales(id, region, amount, sale_date).\n"
                "```sql\n"
                "SELECT region, sale_date, amount,\n"
                "       SUM(amount) OVER (PARTITION BY region ORDER BY sale_date) AS running_total,\n"
                "       RANK() OVER (PARTITION BY region ORDER BY amount DESC) AS rnk\n"
                "FROM sales;\n"
                "```\n"
                "ROW_NUMBER assigns unique sequential integers; RANK leaves gaps on ties; DENSE_RANK does not leave gaps."
            ),
            "expected_sections": ["Intuition", "Query", "Comparison", "Pitfalls"],
            "expected_terms": ["PARTITION BY", "RANK", "DENSE_RANK", "ROW_NUMBER"],
            "expect_code": True,
            "expect_mermaid": False,
            "expect_katex": False,
            "retrieval_queries": [{"query": "Difference between RANK and DENSE_RANK?", "must_contain": "gaps"}],
        },
    ),
    (
        "sql_02_joins_indexes.yaml",
        {
            "id": "sql_02_joins_indexes",
            "category": "sql",
            "mode_id": "cs_sql",
            "target_pages": 2,
            "title": "SQL Joins and B-Tree Indexes",
            "source_text": (
                "Dialect: PostgreSQL. Tables: users(id, email) and orders(id, user_id, total_cents).\n"
                "```sql\n"
                "SELECT u.email, COALESCE(SUM(o.total_cents), 0) AS spend\n"
                "FROM users u\n"
                "LEFT JOIN orders o ON o.user_id = u.id\n"
                "GROUP BY u.email;\n"
                "```\n"
                "INNER JOIN keeps matched rows only; LEFT JOIN preserves unmatched left rows with NULLs. "
                "A B-tree index on orders(user_id) turns sequential scans into index scans for selective lookups. "
                "Postgres does not allow inline ENUM(...) inside CREATE TABLE; use CHECK constraints or CREATE TYPE."
            ),
            "expected_sections": ["Intuition", "Query", "Indexes", "Pitfalls"],
            "expected_terms": ["LEFT JOIN", "B-tree", "sequential scan", "CHECK"],
            "expect_code": True,
            "expect_mermaid": False,
            "expect_katex": False,
            "retrieval_queries": [{"query": "How should enum-like statuses be modeled in PostgreSQL?", "must_contain": "CHECK"}],
        },
    ),
    (
        "th_05_os_virtual_memory.yaml",
        {
            "id": "th_05_os_virtual_memory",
            "category": "core_cs",
            "mode_id": "cs_core",
            "target_pages": 2,
            "title": "OS Virtual Memory and Paging",
            "source_text": (
                "Virtual memory maps per-process virtual addresses to physical frames using page tables. "
                "The TLB (Translation Lookaside Buffer) caches recent virtual-to-physical translations. "
                "On a page fault, the OS suspends the process, loads the page from swap/disk into a free frame, "
                "updates the page table, and restarts the faulting instruction. Thrashing occurs when working sets exceed RAM."
            ),
            "expected_sections": ["Definitions", "Diagram", "Why It Matters", "Exam Questions"],
            "expected_terms": ["TLB", "page fault", "thrashing", "page table"],
            "expect_code": False,
            "expect_mermaid": True,
            "expect_katex": False,
            "retrieval_queries": [{"query": "What causes thrashing?", "must_contain": "working sets"}],
        },
    ),
    (
        "th_06_dbms_normalization.yaml",
        {
            "id": "th_06_dbms_normalization",
            "category": "core_cs",
            "mode_id": "cs_core",
            "target_pages": 2,
            "title": "DBMS Normalization (1NF to BCNF)",
            "source_text": (
                "1NF requires atomic column values with no repeating groups. "
                "2NF removes partial dependencies on composite primary keys. "
                "3NF removes transitive dependencies between non-key attributes. "
                "BCNF requires that for every non-trivial functional dependency X -> Y, X is a superkey."
            ),
            "expected_sections": ["Definitions", "Comparison", "Why It Matters", "Exam Questions"],
            "expected_terms": ["1NF", "2NF", "3NF", "BCNF", "superkey"],
            "expect_code": False,
            "expect_mermaid": False,
            "expect_katex": False,
            "retrieval_queries": [{"query": "What condition defines BCNF?", "must_contain": "superkey"}],
        },
    ),
    (
        "tiny_01_latency_throughput.yaml",
        {
            "id": "tiny_01_latency_throughput",
            "category": "tiny_prompt",
            "mode_id": "cs_concept_explainer",
            "target_pages": 3,
            "title": "Latency vs Throughput",
            "source_text": "Latency vs Throughput",
            "expected_sections": ["Core Definitions", "Trade-Off", "Worked Example", "Quick Revision"],
            "expected_terms": ["latency", "throughput", "concurrency"],
            "expect_code": False,
            "expect_mermaid": True,
            "expect_katex": False,
            "retrieval_queries": [{"query": "Topic requested?", "must_contain": "Latency"}],
        },
    ),
    (
        "tiny_02_consistent_hashing.yaml",
        {
            "id": "tiny_02_consistent_hashing",
            "category": "tiny_prompt",
            "mode_id": "cs_concept_explainer",
            "target_pages": 3,
            "title": "Consistent Hashing Ring",
            "source_text": "Consistent Hashing Ring",
            "expected_sections": ["Core Definitions", "Algorithm", "Trade-Off", "Quick Revision"],
            "expected_terms": ["ring", "hash", "virtual"],
            "expect_code": False,
            "expect_mermaid": True,
            "expect_katex": False,
            "retrieval_queries": [{"query": "Topic requested?", "must_contain": "Hashing"}],
        },
    ),
    (
        "long_01_distributed_systems_30p.yaml",
        {
            "id": "long_01_distributed_systems_30p",
            "category": "long_30p",
            "mode_id": "cs_hld",
            "target_pages": 6,
            "title": "Distributed Systems 30-Page Lecture Digest",
            "source_text": LONG_30P_DIST,
            "expected_sections": ["Overview", "Consensus", "Replication", "Recovery"],
            "expected_terms": ["quorum", "RF=3", "heartbeat", "WAL", "split-brain"],
            "expect_code": False,
            "expect_mermaid": True,
            "expect_katex": False,
            "retrieval_queries": [{"query": "What replication factor is used across modules?", "must_contain": "RF=3"}],
        },
    ),
    (
        "long_02_ml_curriculum_30p.yaml",
        {
            "id": "long_02_ml_curriculum_30p",
            "category": "long_30p",
            "mode_id": "cs_aiml",
            "target_pages": 6,
            "title": "ML Curriculum 30-Page Notes",
            "source_text": LONG_30P_ML,
            "expected_sections": ["Overview", "Optimization", "Regularization", "Evaluation"],
            "expected_terms": ["scaling", "lambda", "mini-batch", "bias-variance", "k-fold"],
            "expect_code": False,
            "expect_mermaid": False,
            "expect_katex": True,
            "retrieval_queries": [{"query": "What batch sizes appear in the curriculum?", "must_contain": "32"}],
        },
    ),
    (
        "tbl_01_sql_vs_nosql_matrix.yaml",
        {
            "id": "tbl_01_sql_vs_nosql_matrix",
            "category": "tables_heavy",
            "mode_id": "cs_hld",
            "target_pages": 2,
            "title": "SQL vs NoSQL Decision Matrix",
            "source_text": (
                "| Dimension | PostgreSQL | MongoDB | Redis |\n"
                "| --- | --- | --- | --- |\n"
                "| Model | Relational | Document | Key-Value |\n"
                "| ACID | Full multi-row | Multi-doc optional | Single-key atomic |\n"
                "| Scaling | Vertical + sharding | Native sharding | Hash-slot cluster |\n"
                "| Typical Read Latency | 1-10 ms | 2-15 ms | < 1 ms |\n"
                "Choose PostgreSQL for joins and financial integrity, MongoDB for flexible nested schemas, Redis for hot caches."
            ),
            "expected_sections": ["Overview", "Comparison", "Trade-offs", "When to Use"],
            "expected_terms": ["PostgreSQL", "MongoDB", "Redis", "ACID", "sharding"],
            "expect_code": False,
            "expect_mermaid": False,
            "expect_katex": False,
            "retrieval_queries": [{"query": "Which store gives under 1 ms read latency?", "must_contain": "Redis"}],
        },
    ),
    (
        "tbl_02_sorting_comparison_table.yaml",
        {
            "id": "tbl_02_sorting_comparison_table",
            "category": "tables_heavy",
            "mode_id": "cs_dsa",
            "target_pages": 2,
            "title": "Sorting Algorithms Comparison",
            "source_text": (
                "| Algorithm | Best | Average | Worst | Space | Stable |\n"
                "| --- | --- | --- | --- | --- | --- |\n"
                "| Merge Sort | O(n log n) | O(n log n) | O(n log n) | O(n) | Yes |\n"
                "| Quick Sort | O(n log n) | O(n log n) | O(n^2) | O(log n) | No |\n"
                "| Heap Sort | O(n log n) | O(n log n) | O(n log n) | O(1) | No |\n"
                "| Insertion Sort | O(n) | O(n^2) | O(n^2) | O(1) | Yes |\n"
                "Timsort blends Merge Sort and Insertion Sort for real-world partially sorted arrays."
            ),
            "expected_sections": ["Intuition", "Comparison", "Complexity", "Edge Cases"],
            "expected_terms": ["Merge Sort", "Quick Sort", "Heap Sort", "Stable", "O(n log n)"],
            "expect_code": False,
            "expect_mermaid": False,
            "expect_katex": False,
            "retrieval_queries": [{"query": "Which O(n log n) worst-case sort uses O(1) space?", "must_contain": "Heap Sort"}],
        },
    ),
    (
        "code_01_lru_cache_impl.yaml",
        {
            "id": "code_01_lru_cache_impl",
            "category": "code_heavy",
            "mode_id": "cs_dsa",
            "target_pages": 2,
            "title": "LRU Cache Implementation",
            "source_text": (
                "An LRU cache achieves O(1) get and put using OrderedDict (hash map + doubly linked list).\n"
                "```python\n"
                "from collections import OrderedDict\n"
                "class LRUCache:\n"
                "    def __init__(self, cap):\n"
                "        self.cap = cap\n"
                "        self.od = OrderedDict()\n"
                "    def get(self, k):\n"
                "        if k not in self.od: return -1\n"
                "        self.od.move_to_end(k)\n"
                "        return self.od[k]\n"
                "    def put(self, k, v):\n"
                "        if k in self.od: self.od.move_to_end(k)\n"
                "        self.od[k] = v\n"
                "        if len(self.od) > self.cap: self.od.popitem(last=False)\n"
                "c = LRUCache(2); c.put(1,10); c.put(2,20); c.get(1); c.put(3,30)\n"
                "print(c.get(2), c.get(1))\n"
                "# Expected Output:\n"
                "# -1 10\n"
                "```\n"
                "Time O(1) per op, Space O(cap)."
            ),
            "expected_sections": ["Intuition", "Algorithm", "Code", "Complexity"],
            "expected_terms": ["OrderedDict", "O(1)", "evict", "move_to_end"],
            "expect_code": True,
            "expect_mermaid": False,
            "expect_katex": False,
            "retrieval_queries": [{"query": "What data structures give O(1) LRU?", "must_contain": "OrderedDict"}],
        },
    ),
    (
        "code_02_trie_prefix_tree.yaml",
        {
            "id": "code_02_trie_prefix_tree",
            "category": "code_heavy",
            "mode_id": "cs_dsa",
            "target_pages": 2,
            "title": "Trie Prefix Tree",
            "source_text": (
                "A Trie stores strings character-by-character so insert, search, and starts_with take O(L) time "
                "where L is word length.\n"
                "```python\n"
                "class Trie:\n"
                "    def __init__(self): self.root = {}\n"
                "    def insert(self, w):\n"
                "        n = self.root\n"
                "        for ch in w: n = n.setdefault(ch, {})\n"
                "        n['$'] = True\n"
                "    def starts_with(self, p):\n"
                "        n = self.root\n"
                "        for ch in p:\n"
                "            if ch not in n: return False\n"
                "            n = n[ch]\n"
                "        return True\n"
                "t = Trie(); t.insert('algo'); print(t.starts_with('al'), t.starts_with('az'))\n"
                "# Expected Output:\n"
                "# True False\n"
                "```\n"
                "Space is O(total characters inserted)."
            ),
            "expected_sections": ["Intuition", "Algorithm", "Code", "Complexity"],
            "expected_terms": ["prefix", "O(L)", "root", "sentinel"],
            "expect_code": True,
            "expect_mermaid": True,
            "expect_katex": False,
            "retrieval_queries": [{"query": "What is lookup time complexity in a Trie?", "must_contain": "O(L)"}],
        },
    ),
    (
        "edge_01_currency_vs_math.yaml",
        {
            "id": "edge_01_currency_vs_math",
            "category": "math_code_edge",
            "mode_id": "cs_hld",
            "target_pages": 2,
            "title": "Cloud Cost Estimate: Currency vs Math",
            "source_text": (
                "An instance costs $50/month and storage costs $100/month. With 10 instances, total compute is "
                "$500/month and grand total is $600/month. Queue concurrency follows Little's Law:\n"
                "$$L = \\lambda \\times W$$\n"
                "Do not confuse literal dollar signs like $50 and $100 with inline LaTeX math delimiters."
            ),
            "expected_sections": ["Assumptions", "Capacity", "Formula", "Summary"],
            "expected_terms": ["$50", "$100", "$600", "Little"],
            "expect_code": False,
            "expect_mermaid": False,
            "expect_katex": True,
            "retrieval_queries": [{"query": "What is the grand total monthly cost?", "must_contain": "$600"}],
        },
    ),
    (
        "edge_02_conflicting_multisource.yaml",
        {
            "id": "edge_02_conflicting_multisource",
            "category": "consistency_edge",
            "mode_id": "cs_hld",
            "target_pages": 2,
            "title": "Multi-Source Conflict Detection (API Rate Limits)",
            "source_text": (
                "[Source A: architecture_v1.md] API gateway allows 100 requests/second per tenant with Redis TTL 300 seconds.\n"
                "[Source B: ops_memo_v2.md] API gateway allows 500 requests/second per tenant with Redis TTL 60 seconds.\n"
                "Notes must surface conflicts explicitly rather than silently choosing one number."
            ),
            "expected_sections": ["Requirements", "Conflicts", "Assumptions", "Summary"],
            "expected_terms": ["100", "500", "300", "60", "conflict"],
            "expect_code": False,
            "expect_mermaid": False,
            "expect_katex": False,
            "retrieval_queries": [{"query": "What TTL values disagree across sources?", "must_contain": "300"}],
        },
    ),
]


def main() -> None:
    GOLDEN.mkdir(parents=True, exist_ok=True)
    for fname, data in NEW_CASES:
        out = GOLDEN / fname
        out.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")
    total = len(list(GOLDEN.glob("*.yaml")))
    print(f"Wrote {len(NEW_CASES)} new golden cases. Total in evals/golden/: {total}")


if __name__ == "__main__":
    main()
