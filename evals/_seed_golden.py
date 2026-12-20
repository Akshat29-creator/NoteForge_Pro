"""Generate the 24 curated golden eval cases under evals/golden/ (DSA, ML, System Design, Theory, OCR, Hinglish)."""

from __future__ import annotations

from pathlib import Path

import yaml

GOLDEN_DIR = Path(__file__).resolve().parent / "golden"

CASES = [
    # --- DSA (5) ---
    {
        "id": "dsa_01_binary_search", "category": "dsa", "mode_id": "cs_dsa", "target_pages": 2,
        "title": "Binary Search",
        "source_text": "Binary search locates a target in a sorted array by halving [lo, hi] each step. mid = lo + (hi - lo) // 2 avoids overflow. Best O(1), avg/worst O(log n), space O(1). Edge cases: empty array returns -1, loop uses <=.\n```python\ndef bs(a, t):\n    lo, hi = 0, len(a)-1\n    while lo <= hi:\n        m = lo + (hi - lo)//2\n        if a[m] == t: return m\n        if a[m] < t: lo = m + 1\n        else: hi = m - 1\n    return -1\nprint(bs([1,3,5,7], 5))\n# Expected Output: 2\n```",
        "expected_sections": ["Intuition", "Algorithm", "Code", "Complexity"],
        "expected_terms": ["O(log n)", "O(1)", "sorted", "lo", "hi"],
        "expect_code": True, "expect_mermaid": False, "expect_katex": False,
        "retrieval_queries": [{"query": "How do we avoid integer overflow in midpoint calculation?", "must_contain": "overflow"}],
    },
    {
        "id": "dsa_02_two_pointers", "category": "dsa", "mode_id": "cs_dsa", "target_pages": 2,
        "title": "Two Pointers",
        "source_text": "Two pointers scan a sorted array from both ends (left=0, right=n-1) to find pairs summing to target in O(n) time and O(1) space. If sum < target advance left; if sum > target decrement right.\n```python\ndef two_sum_sorted(nums, target):\n    l, r = 0, len(nums) - 1\n    while l < r:\n        s = nums[l] + nums[r]\n        if s == target: return (l, r)\n        if s < target: l += 1\n        else: r -= 1\n    return None\nprint(two_sum_sorted([2,7,11,15], 9))\n# Expected Output: (0, 1)\n```",
        "expected_sections": ["Intuition", "Code", "Complexity"],
        "expected_terms": ["O(n)", "O(1)", "sorted"],
        "expect_code": True, "expect_mermaid": False, "expect_katex": False,
        "retrieval_queries": [{"query": "What happens when pair sum is smaller than target?", "must_contain": "advance left"}],
    },
    {
        "id": "dsa_03_sliding_window", "category": "dsa", "mode_id": "cs_dsa", "target_pages": 2,
        "title": "Sliding Window",
        "source_text": "Sliding window maintains a contiguous subarray [l..r] for longest substring or subarray sum problems. Expand r each step and shrink l while constraint breaks. Time complexity is O(n) amortized since each pointer moves at most n times.",
        "expected_sections": ["Intuition", "Complexity"],
        "expected_terms": ["contiguous", "O(n)", "amortized"],
        "expect_code": False, "expect_mermaid": True, "expect_katex": False,
        "retrieval_queries": [{"query": "Why is sliding window O(n) time?", "must_contain": "at most n times"}],
    },
    {
        "id": "dsa_04_bfs_shortest_path", "category": "dsa", "mode_id": "cs_dsa", "target_pages": 2,
        "title": "BFS Shortest Path",
        "source_text": "Breadth-First Search uses a FIFO queue to explore unweighted graphs level by level, guaranteeing shortest path in O(V + E) time and O(V) space. Mark nodes visited upon enqueueing to avoid duplicate queue entries.",
        "expected_sections": ["Intuition", "Complexity"],
        "expected_terms": ["FIFO", "O(V + E)", "visited"],
        "expect_code": False, "expect_mermaid": True, "expect_katex": False,
        "retrieval_queries": [{"query": "When should nodes be marked visited in BFS?", "must_contain": "upon enqueueing"}],
    },
    {
        "id": "dsa_05_dijkstra", "category": "dsa", "mode_id": "cs_dsa", "target_pages": 2,
        "title": "Dijkstra Algorithm",
        "source_text": "Dijkstra computes single-source shortest paths on graphs with non-negative edge weights using a min-heap priority queue. Complexity with binary heap is O((V + E) log V). Fails on negative weight edges because finalized distances may shrink later.",
        "expected_sections": ["Intuition", "Complexity"],
        "expected_terms": ["non-negative", "min-heap", "O((V + E) log V)"],
        "expect_code": False, "expect_mermaid": False, "expect_katex": False,
        "retrieval_queries": [{"query": "Why does Dijkstra fail with negative edges?", "must_contain": "finalized distances"}],
    },
    # --- ML / DL (5) ---
    {
        "id": "ml_01_logistic_regression", "category": "ml", "mode_id": "cs_aiml", "target_pages": 2,
        "title": "Logistic Regression",
        "source_text": "Logistic regression outputs binary probability via sigmoid $$p(y=1|x)=\\frac{1}{1+e^{-(w^Tx+b)}}$$ where x=features, w=weights, b=bias, y in {0,1}. Minimizes binary cross-entropy loss with gradient descent. Sensitive to unscaled features.",
        "expected_sections": ["Intuition", "Math", "Pitfalls"],
        "expected_terms": ["sigmoid", "cross-entropy", "gradient descent"],
        "expect_code": False, "expect_mermaid": False, "expect_katex": True,
        "retrieval_queries": [{"query": "What loss function does logistic regression minimize?", "must_contain": "binary cross-entropy"}],
    },
    {
        "id": "ml_02_gradient_descent", "category": "ml", "mode_id": "cs_aiml", "target_pages": 2,
        "title": "Gradient Descent",
        "source_text": "Gradient descent updates parameters iteratively: $$\\theta \\leftarrow \\theta - \\eta \\nabla L(\\theta)$$ where \\theta=parameters, \\eta=learning rate, L=loss. Large \\eta causes divergence or oscillation; tiny \\eta converges slowly. Variants: SGD, mini-batch, Adam.",
        "expected_sections": ["Intuition", "Math"],
        "expected_terms": ["learning rate", "SGD", "Adam"],
        "expect_code": False, "expect_mermaid": False, "expect_katex": True,
        "retrieval_queries": [{"query": "What happens if learning rate is too large?", "must_contain": "divergence"}],
    },
    {
        "id": "ml_03_decision_trees", "category": "ml", "mode_id": "cs_aiml", "target_pages": 2,
        "title": "Decision Trees",
        "source_text": "Decision trees recursively split features to reduce impurity (Gini or Entropy). High max_depth overfits training noise; pruning and min_samples_leaf reduce variance. Random Forest bags many trees to lower variance without scaling features.",
        "expected_sections": ["Intuition", "Evaluation"],
        "expected_terms": ["Gini", "Entropy", "overfit", "variance"],
        "expect_code": False, "expect_mermaid": True, "expect_katex": False,
        "retrieval_queries": [{"query": "How do you reduce overfitting in a decision tree?", "must_contain": "pruning"}],
    },
    {
        "id": "ml_04_attention_transformer", "category": "ml", "mode_id": "cs_aiml", "target_pages": 2,
        "title": "Scaled Dot-Product Attention",
        "source_text": "Self-attention computes $$\\text{Attn}(Q,K,V)=\\text{softmax}\\left(\\frac{QK^T}{\\sqrt{d_k}}\\right)V$$ where Q=query, K=key, V=value, d_k=key dimension. Scaling by sqrt(d_k) stops large dot products from pushing softmax into flat tiny-gradient regions. Complexity is O(n^2 d) in sequence length n.",
        "expected_sections": ["Intuition", "Math"],
        "expected_terms": ["softmax", "d_k", "O(n^2"],
        "expect_code": False, "expect_mermaid": False, "expect_katex": True,
        "retrieval_queries": [{"query": "Why divide QK^T by sqrt(d_k)?", "must_contain": "tiny-gradient"}],
    },
    {
        "id": "ml_05_bias_variance", "category": "ml", "mode_id": "cs_aiml", "target_pages": 2,
        "title": "Bias-Variance Tradeoff",
        "source_text": "Expected generalization error decomposes into Bias^2 + Variance + irreducible noise. High bias causes underfitting (model too simple). High variance causes overfitting (model memorizes training noise). Regularization increases bias slightly to reduce variance.",
        "expected_sections": ["Intuition", "Pitfalls"],
        "expected_terms": ["Bias", "Variance", "underfitting", "overfitting"],
        "expect_code": False, "expect_mermaid": False, "expect_katex": False,
        "retrieval_queries": [{"query": "What are the three components of expected error?", "must_contain": "irreducible noise"}],
    },
    # --- System Design (4) ---
    {
        "id": "sd_01_url_shortener", "category": "system_design", "mode_id": "cs_hld", "target_pages": 3,
        "title": "URL Shortener",
        "source_text": "POST /api/shorten creates base62 code; GET /{code} returns HTTP 302 redirect for analytics (301 skips server hit). 1M writes/day = 11.6 w/s; 100M reads/day = 1,157 r/s. Load balancer -> stateless API -> Redis read-through cache -> sharded DB.",
        "expected_sections": ["Requirements", "Architecture", "Trade-offs"],
        "expected_terms": ["302", "Redis", "11.6", "1,157"],
        "expect_code": False, "expect_mermaid": True, "expect_katex": False,
        "retrieval_queries": [{"query": "Difference between HTTP 301 and 302 redirect?", "must_contain": "analytics"}],
    },
    {
        "id": "sd_02_rate_limiter", "category": "system_design", "mode_id": "cs_hld", "target_pages": 2,
        "title": "Distributed Rate Limiter",
        "source_text": "Token bucket allows bursts up to bucket capacity while refilling at fixed rate. Sliding window counter reduces boundary spike compared to fixed window. Store counters in Redis using atomic Lua scripts to eliminate race conditions across gateway nodes.",
        "expected_sections": ["Requirements", "Architecture", "Trade-offs"],
        "expected_terms": ["Token bucket", "Redis", "Lua"],
        "expect_code": False, "expect_mermaid": True, "expect_katex": False,
        "retrieval_queries": [{"query": "How are race conditions avoided in distributed Redis counters?", "must_contain": "Lua scripts"}],
    },
    {
        "id": "sd_03_load_balancer", "category": "system_design", "mode_id": "cs_hld", "target_pages": 2,
        "title": "Load Balancer Design",
        "source_text": "L4 load balancers route by IP/port TCP/UDP (fast, low CPU). L7 inspects HTTP path/headers for smart routing and SSL termination. Algorithms: round robin, least connections, weighted, IP hash. Active GET /health checks drop unhealthy backends.",
        "expected_sections": ["Requirements", "Trade-offs"],
        "expected_terms": ["L4", "L7", "least connections", "health"],
        "expect_code": False, "expect_mermaid": True, "expect_katex": False,
        "retrieval_queries": [{"query": "Which layer inspects HTTP headers?", "must_contain": "L7"}],
    },
    {
        "id": "sd_04_notification_queue", "category": "system_design", "mode_id": "cs_hld", "target_pages": 2,
        "title": "Notification Service",
        "source_text": "Fan-out via Kafka message queue decouples API intake from slow APNs/FCM/SMS workers. Add dead-letter queue (DLQ) for poison messages after exponential backoff retries. Deduplicate using idempotency keys per notification event.",
        "expected_sections": ["Requirements", "Architecture"],
        "expected_terms": ["Kafka", "DLQ", "idempotency"],
        "expect_code": False, "expect_mermaid": True, "expect_katex": False,
        "retrieval_queries": [{"query": "How are failing poison messages handled?", "must_contain": "dead-letter queue"}],
    },
    # --- Core CS Theory (4) ---
    {
        "id": "th_01_os_deadlock", "category": "theory", "mode_id": "cs_core", "target_pages": 2,
        "title": "OS Deadlock Conditions",
        "source_text": "Coffman's 4 necessary deadlock conditions: Mutual Exclusion, Hold and Wait, No Preemption, Circular Wait. Break any one condition to prevent deadlock (e.g., global lock ordering breaks Circular Wait). Banker's algorithm avoids unsafe states dynamically.",
        "expected_sections": ["Definitions", "Comparison"],
        "expected_terms": ["Mutual Exclusion", "Circular Wait", "Banker"],
        "expect_code": False, "expect_mermaid": False, "expect_katex": False,
        "retrieval_queries": [{"query": "How does lock ordering prevent deadlock?", "must_contain": "Circular Wait"}],
    },
    {
        "id": "th_02_dbms_acid", "category": "theory", "mode_id": "cs_core", "target_pages": 2,
        "title": "DBMS ACID and Isolation",
        "source_text": "ACID guarantees Atomicity (undo log), Consistency, Isolation (MVCC/locks), Durability (WAL write-ahead log). Isolation levels: Read Uncommitted, Read Committed, Repeatable Read, Serializable. Higher isolation prevents dirty/non-repeatable/phantom reads at concurrency cost.",
        "expected_sections": ["Definitions", "Comparison"],
        "expected_terms": ["Atomicity", "WAL", "MVCC", "Serializable"],
        "expect_code": False, "expect_mermaid": False, "expect_katex": False,
        "retrieval_queries": [{"query": "Which log ensures durability on crash?", "must_contain": "WAL"}],
    },
    {
        "id": "th_03_tcp_handshake", "category": "theory", "mode_id": "cs_core", "target_pages": 1,
        "title": "TCP Three-Way Handshake",
        "source_text": "TCP establishes reliable connection via SYN -> SYN-ACK -> ACK exchanging initial sequence numbers (ISN). Flow control uses receiver advertised window (rwnd); congestion control uses cwnd with slow start and AIMD.",
        "expected_sections": ["Definitions"],
        "expected_terms": ["SYN", "SYN-ACK", "ACK", "cwnd"],
        "expect_code": False, "expect_mermaid": True, "expect_katex": False,
        "retrieval_queries": [{"query": "What distinguishes rwnd from cwnd?", "must_contain": "advertised window"}],
    },
    {
        "id": "th_04_cap_theorem", "category": "theory", "mode_id": "cs_core", "target_pages": 2,
        "title": "CAP and PACELC",
        "source_text": "During a network partition (P), distributed data stores choose between Consistency (C) and Availability (A). PACELC extends CAP: Else (no partition), choose between Latency (L) and Consistency (C). Example: DynamoDB/Cassandra tune toward AP/EL.",
        "expected_sections": ["Definitions"],
        "expected_terms": ["partition", "Consistency", "Availability", "PACELC"],
        "expect_code": False, "expect_mermaid": False, "expect_katex": False,
        "retrieval_queries": [{"query": "What does the ELC part of PACELC mean?", "must_contain": "Latency"}],
    },
    # --- Messy OCR Text (3) ---
    {
        "id": "ocr_01_noisy_heap_scan", "category": "ocr", "mode_id": "cs_dsa", "target_pages": 2,
        "title": "Binary Heap OCR Scan",
        "source_text": "BlNARY HEAP — lcturc note pg4\nComplctc bin@ry trce st0red in arr4y:\nparcnt(i)=(i-1)//2 , left=2*i+1 , right=2*i+2\npush -> append & sift-up O(l0g n)\npop  -> swap root w/ last & sift-down O(log n)\nbuild heap from n items = O(n) NOT O(n log n)!!",
        "expected_sections": ["Intuition", "Complexity"],
        "expected_terms": ["O(log n)", "O(n)", "sift"],
        "expect_code": False, "expect_mermaid": False, "expect_katex": False,
        "retrieval_queries": [{"query": "What is the time complexity of building a heap from n items?", "must_contain": "build heap"}],
    },
    {
        "id": "ocr_02_whiteboard_cache", "category": "ocr", "mode_id": "cs_hld", "target_pages": 1,
        "title": "Caching Strategies Whiteboard",
        "source_text": "[WB photo blurred corner]\nCache-Aside: app checks cache -> miss -> DB -> set cache\nWrite-Thru: write cache+DB sync (safe, slow)\nWrite-Back: write cache only, async flush (fast, risk data loss!)\nLRU evicts least recently uscd key using hash map + doubly linked list O(1)",
        "expected_sections": ["Trade-offs"],
        "expected_terms": ["Cache-Aside", "Write-Back", "LRU", "O(1)"],
        "expect_code": False, "expect_mermaid": False, "expect_katex": False,
        "retrieval_queries": [{"query": "Which caching strategy risks losing writes?", "must_contain": "Write-Back"}],
    },
    {
        "id": "ocr_03_skewed_b_tree", "category": "ocr", "mode_id": "cs_core", "target_pages": 1,
        "title": "B+ Tree Index Notes",
        "source_text": "DBMS ch11 scan\nB+Tree keeps ALL row pointers/values at LEAF nodes linked in a doubly linked list -> super fast RANGE queries!\nInternal nodes only store separator keys -> high fanout -> height ~3-4 even for millions of rows -> minimal disk I/O seeks.",
        "expected_sections": ["Definitions"],
        "expected_terms": ["leaf", "range", "fanout"],
        "expect_code": False, "expect_mermaid": False, "expect_katex": False,
        "retrieval_queries": [{"query": "Why are range queries fast in B+ trees?", "must_contain": "linked"}],
    },
    # --- Hinglish (3) ---
    {
        "id": "hi_01_hashmap_hinglish", "category": "hinglish", "mode_id": "cs_dsa", "target_pages": 2,
        "title": "Hash Map Kaise Kaam Karta Hai",
        "source_text": "Hash map key ko hash function se bucket index mein convert karta hai. Average lookup, insert, aur delete O(1) hota hai. Agar do keys same bucket pe aaye toh collision hota hai — chaining (linked list) ya open addressing se solve karte hain. Load factor zyada ho toh resize (rehash) karte hain.",
        "expected_sections": ["Intuition", "Complexity"],
        "expected_terms": ["O(1)", "collision", "chaining", "rehash"],
        "expect_code": False, "expect_mermaid": False, "expect_katex": False,
        "retrieval_queries": [{"query": "Jab do keys same bucket mein aayein toh kya hota hai?", "must_contain": "collision"}],
    },
    {
        "id": "hi_02_overfitting_hinglish", "category": "hinglish", "mode_id": "cs_aiml", "target_pages": 2,
        "title": "Overfitting aur Regularization",
        "source_text": "Overfitting tab hota hai jab model training data ko yaad kar leta hai lekin test data pe achha perform nahi karta. Isko rokne ke liye L2 regularization (weight decay), dropout, early stopping, aur zyada training data use karte hain.",
        "expected_sections": ["Intuition", "Pitfalls"],
        "expected_terms": ["Overfitting", "dropout", "early stopping"],
        "expect_code": False, "expect_mermaid": False, "expect_katex": False,
        "retrieval_queries": [{"query": "Overfitting rokne ke kaunse tareeke hain?", "must_contain": "dropout"}],
    },
    {
        "id": "hi_03_indexing_hinglish", "category": "hinglish", "mode_id": "cs_core", "target_pages": 1,
        "title": "SQL Index Samajh",
        "source_text": "SQL index book ke table of contents jaisa hota hai — bina index ke SELECT WHERE poora table scan karta hai O(N). Index banane se reads fast ho jaate hain (O(log N) B-Tree), lekin INSERT/UPDATE thoda slow hota hai kyunki index bhi update karna padta hai.",
        "expected_sections": ["Definitions"],
        "expected_terms": ["index", "O(log N)", "INSERT"],
        "expect_code": False, "expect_mermaid": False, "expect_katex": False,
        "retrieval_queries": [{"query": "Index banane ka downside kya hota hai?", "must_contain": "slow"}],
    },
]


def main() -> None:
    GOLDEN_DIR.mkdir(parents=True, exist_ok=True)
    for case in CASES:
        out = GOLDEN_DIR / f"{case['id']}.yaml"
        out.write_text(yaml.safe_dump(case, sort_keys=False, allow_unicode=True), encoding="utf-8")
    print(f"Wrote {len(CASES)} golden eval cases to {GOLDEN_DIR}")


if __name__ == "__main__":
    main()
