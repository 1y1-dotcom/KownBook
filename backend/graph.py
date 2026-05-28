import re

from chunking import tokenize


GRAPH_TEMPLATES = {
    "algorithm_problem_solution": {
        "label": "算法与数据结构图谱",
        "node_types": ["scenario", "thinking_model", "solution", "implementation", "complexity_boundary"],
        "relation_types": ["solves", "optimized_by", "alternative", "implements", "depends_on", "applies_to", "contrasts_with"],
        "default_relation": "solves",
        "depth_profile": ["scenario", "thinking_model", "solution", "implementation", "complexity_boundary"],
        "path_skeleton": "场景 -> 思维模型 -> 方案/算法 -> 实现/变体 -> 复杂度/适用边界",
        "entity_types": ["算法名称", "问题场景", "思维模型", "复杂度结论"],
    },
    "systems_layered": {
        "label": "底层系统与架构图谱",
        "node_types": ["hardware", "kernel", "runtime", "application", "language_abstraction", "mechanism"],
        "relation_types": ["abstracts", "implements", "triggers", "depends_on", "maps_to", "manages"],
        "default_relation": "maps_to",
        "depth_profile": ["hardware", "kernel", "runtime", "application"],
        "path_skeleton": "硬件 -> 内核/运行时 -> 应用/语言抽象",
        "entity_types": ["硬件组件", "系统机制", "语言抽象", "异常触发"],
    },
    "fullstack_component_dependency": {
        "label": "全栈工程依赖图谱",
        "node_types": ["entry_component", "data_access", "service_api", "storage", "styling", "runtime", "auth"],
        "relation_types": ["depends_on", "fetches_data_with", "calls", "styled_by", "renders", "persists_to", "authenticates_with"],
        "default_relation": "depends_on",
        "depth_profile": ["entry_component", "data_access", "service_api", "storage", "styling", "runtime"],
        "path_skeleton": "入口组件 -> 数据访问 -> 服务/API -> 存储/样式/运行环境",
        "entity_types": ["框架组件", "数据库访问", "API 接口", "样式系统"],
    },
}

GRAPH_MODE_ALIASES = {**{mode: mode for mode in GRAPH_TEMPLATES}, "auto": "auto"}


def slugify_graph_name(name):
    return "node-" + re.sub(r"[^a-z0-9一-龥]+", "-", str(name or "").lower()).strip("-")


def graph_text_blob(kb):
    document_names = " ".join(doc.get("name", "") for doc in kb.get("documents", []))
    text_content = " ".join(chunk.get("text", "") for chunk in kb.get("chunks", []))
    return f"{document_names}\n{text_content}".lower()


def graph_template(mode):
    return GRAPH_TEMPLATES.get(mode, GRAPH_TEMPLATES["algorithm_problem_solution"])


def _mode_score(patterns, text):
    return sum(1 for pattern in patterns if re.search(pattern, text, flags=re.IGNORECASE))


def detect_graph_mode(kb, requested_mode="auto"):
    requested = GRAPH_MODE_ALIASES.get(str(requested_mode or "auto"), "auto")
    if requested != "auto":
        return {
            "mode": requested,
            "label": graph_template(requested)["label"],
            "strategy": "manual_override",
            "scores": {},
            "reason": f"Forced to {requested}.",
        }

    text = graph_text_blob(kb)
    scores = {
        "algorithm_problem_solution": _mode_score(
            [r"算法", r"复杂度", r"数据结构", r"排序", r"查询", r"dp", r"动态规划", r"图论", r"树", r"rmq", r"线段树", r"前缀和"],
            text,
        ),
        "systems_layered": _mode_score(
            [r"虚拟内存", r"内核", r"进程", r"中断", r"mmu", r"操作系统", r"硬件", r"指针", r"缓存", r"调度"],
            text,
        ),
        "fullstack_component_dependency": _mode_score(
            [r"组件", r"api", r"数据库", r"前端", r"后端", r"框架", r"css", r"路由", r"服务", r"部署"],
            text,
        ),
    }
    mode = max(scores, key=lambda key: scores[key])
    if scores[mode] < 1:
        mode = "algorithm_problem_solution"
    return {
        "mode": mode,
        "label": graph_template(mode)["label"],
        "strategy": "auto_detected",
        "scores": scores,
        "reason": f"Detected from material keywords with top score {scores.get(mode, 0)}.",
    }


def chunk_ids_for_aliases(kb, aliases, limit=4):
    lowered_aliases = [str(alias).lower() for alias in aliases if alias]
    ids = []
    for chunk in kb.get("chunks", []):
        text = str(chunk.get("text", "")).lower()
        if any(alias in text for alias in lowered_aliases):
            ids.append(chunk.get("id"))
        if len(ids) >= limit:
            break
    return [item for item in ids if item]


def make_graph_node(kb, name, node_type, aliases=None, summary="", importance=1.0, metadata=None):
    aliases = aliases or [name]
    source_ids = chunk_ids_for_aliases(kb, aliases)
    hit_count = max(1, len(source_ids))
    return {
        "id": slugify_graph_name(name),
        "name": name,
        "type": node_type,
        "category": node_type,
        "summary": summary or f"{name} is a key node in the current graph mode.",
        "keywords": list(dict.fromkeys([name, *aliases])),
        "sourceChunkIds": source_ids,
        "importance": float(importance),
        "value": hit_count,
        "symbolSize": min(72, 34 + hit_count * 8),
        "mastery": 0.82,
        "weak": False,
        "metadata": metadata or {},
    }


def make_graph_link(source, target, relation_type, label, reason="", weight=1.0, metadata=None):
    return {
        "id": f"edge-{slugify_graph_name(source)}-{slugify_graph_name(target)}-{relation_type}",
        "source": slugify_graph_name(source),
        "target": slugify_graph_name(target),
        "type": relation_type,
        "label": label,
        "value": label,
        "weight": float(weight),
        "reason": reason,
        "metadata": metadata or {},
    }


def unique_graph_nodes(nodes):
    deduped = []
    seen = set()
    for node in nodes:
        if node["id"] in seen:
            continue
        seen.add(node["id"])
        deduped.append(node)
    return deduped


def unique_graph_links(links):
    deduped = []
    seen = set()
    for link in links:
        key = (link["source"], link["target"], link["type"])
        if key in seen:
            continue
        seen.add(key)
        deduped.append(link)
    return deduped


def _algorithm_graph(kb):
    text = graph_text_blob(kb)
    nodes = [
        make_graph_node(
            kb,
            "二维 RMQ 问题" if "二维" in text or "rmq" in text else "静态区间查询",
            "scenario",
            aliases=["二维 rmq", "二维 rmq 问题", "静态区间", "区间查询", "rmq"],
            summary="A problem scenario focused on static range query speed.",
            metadata={"scenario": "static_query"},
        ),
        make_graph_node(
            kb,
            "静态预处理 + 常数时间查询",
            "thinking_model",
            aliases=["预处理", "静态查询", "常数时间查询"],
            summary="Precompute enough structure so each query is cheap.",
            metadata={"thinkingModel": "precompute_then_query"},
        ),
    ]
    if re.search(r"st表|稀疏表", text):
        nodes.append(
            make_graph_node(
                kb,
                "ST表",
                "solution",
                aliases=["st表", "稀疏表", "sparse table"],
                summary="Sparse table for static RMQ-style queries.",
                metadata={"complexity": {"query": "O(1)", "update": "O(N log N) rebuild"}, "tradeoffs": ["best for static queries"]},
            )
        )
        nodes.append(
            make_graph_node(
                kb,
                "稀疏表预处理",
                "implementation",
                aliases=["稀疏表预处理", "倍增表", "sparse table preprocess"],
                summary="Build logs and jump table before queries.",
            )
        )
    if re.search(r"前缀和|二维前缀和", text):
        nodes.append(
            make_graph_node(
                kb,
                "二维前缀和",
                "solution",
                aliases=["二维前缀和", "prefix sum", "二维累积和"],
                summary="2D prefix sums answer static submatrix sums in O(1).",
                metadata={"complexity": {"query": "O(1)", "update": "O(NM) rebuild"}, "tradeoffs": ["great for rectangle sums"]},
            )
        )
        nodes.append(
            make_graph_node(
                kb,
                "二维累积和矩阵",
                "implementation",
                aliases=["二维累积和", "积分图"],
                summary="Store cumulative sums for rectangular inclusion-exclusion.",
            )
        )
    if re.search(r"线段树|高频更新|fenwick|树状数组", text):
        nodes.append(
            make_graph_node(
                kb,
                "线段树",
                "solution",
                aliases=["线段树", "segment tree", "高频更新"],
                summary="A dynamic structure when range updates or point updates are frequent.",
                metadata={"complexity": {"query": "O(log N)", "update": "O(log N)"}, "tradeoffs": ["better for updates"]},
            )
        )
    nodes.append(
        make_graph_node(
            kb,
            "复杂度与适用边界",
            "complexity_boundary",
            aliases=["复杂度", "适用场景", "高频更新", "静态查询"],
            summary="Capture query/update tradeoffs between competing solutions.",
        )
    )
    nodes = unique_graph_nodes(nodes)

    links = [
        make_graph_link("二维 RMQ 问题" if "二维" in text or "rmq" in text else "静态区间查询", "静态预处理 + 常数时间查询", "applies_to", "适用"),
    ]
    node_names = {node["name"] for node in nodes}
    if "ST表" in node_names:
        links.extend(
            [
                make_graph_link("静态预处理 + 常数时间查询", "ST表", "solves", "求解"),
                make_graph_link("ST表", "稀疏表预处理", "implements", "实现方式"),
                make_graph_link("ST表", "复杂度与适用边界", "applies_to", "复杂度"),
            ]
        )
    if "二维前缀和" in node_names:
        links.extend(
            [
                make_graph_link("静态预处理 + 常数时间查询", "二维前缀和", "solves", "求解"),
                make_graph_link("二维前缀和", "二维累积和矩阵", "implements", "实现方式"),
                make_graph_link("二维前缀和", "复杂度与适用边界", "applies_to", "复杂度"),
            ]
        )
    if "ST表" in node_names and "二维前缀和" in node_names:
        links.append(make_graph_link("ST表", "二维前缀和", "alternative", "替代方案", metadata={"condition": "static_range_queries"}))
    if "线段树" in node_names:
        links.extend(
            [
                make_graph_link("线段树", "复杂度与适用边界", "optimized_by", "更新友好", metadata={"condition": "high_frequency_updates"}),
                make_graph_link("线段树", "ST表", "contrasts_with", "对比"),
            ]
        )
    return unique_graph_links(links), nodes


def _systems_graph(kb):
    nodes = unique_graph_nodes(
        [
            make_graph_node(kb, "C语言指针", "language_abstraction", aliases=["c 语言指针", "c语言指针", "pointer"]),
            make_graph_node(kb, "虚拟内存", "kernel", aliases=["虚拟内存", "virtual memory"]),
            make_graph_node(kb, "MMU", "hardware", aliases=["mmu", "内存管理单元"]),
            make_graph_node(kb, "缺页异常", "mechanism", aliases=["缺页异常", "page fault"]),
        ]
    )
    links = unique_graph_links(
        [
            make_graph_link("C语言指针", "虚拟内存", "maps_to", "地址映射"),
            make_graph_link("MMU", "虚拟内存", "implements", "硬件实现"),
            make_graph_link("虚拟内存", "缺页异常", "triggers", "触发"),
        ]
    )
    return links, nodes


def _fullstack_graph(kb):
    nodes = unique_graph_nodes(
        [
            make_graph_node(kb, "Server Component", "entry_component", aliases=["server component", "next.js", "nextjs"]),
            make_graph_node(kb, "Prisma", "data_access", aliases=["prisma"]),
            make_graph_node(kb, "Route Handler API", "service_api", aliases=["route handler", "api"]),
            make_graph_node(kb, "Tailwind CSS", "styling", aliases=["tailwind", "tailwind css"]),
        ]
    )
    links = unique_graph_links(
        [
            make_graph_link("Server Component", "Prisma", "fetches_data_with", "数据获取"),
            make_graph_link("Server Component", "Tailwind CSS", "styled_by", "样式"),
            make_graph_link("Server Component", "Route Handler API", "calls", "调用"),
        ]
    )
    return links, nodes


def extract_graph(kb, graph_mode="auto"):
    from learning_route import augment_graph_for_learning_route

    detection = detect_graph_mode(kb, graph_mode)
    mode = detection["mode"]
    template = graph_template(mode)
    if mode == "systems_layered":
        links, nodes = _systems_graph(kb)
    elif mode == "fullstack_component_dependency":
        links, nodes = _fullstack_graph(kb)
    else:
        links, nodes = _algorithm_graph(kb)
    graph = {
        "engine": "KnowBook template-driven GraphRAG JSON",
        "mode": mode,
        "modeLabel": template["label"],
        "detection": detection,
        "allowedNodeTypes": template["node_types"],
        "allowedRelationTypes": template["relation_types"],
        "categories": [{"name": name} for name in template["node_types"]],
        "depthProfile": template["depth_profile"],
        "metadata": {
            "pathSkeleton": template["path_skeleton"],
            "ragflowGuidance": {
                "entityTypes": template["entity_types"],
                "relationDictionary": template["relation_types"],
            },
        },
        "nodes": nodes,
        "links": links,
    }
    return augment_graph_for_learning_route(graph, kb)
