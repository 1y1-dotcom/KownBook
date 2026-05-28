import math
import re

from chunking import tokenize, resolve_synonym, SYNONYM_MAP
from graph import slugify_graph_name


def _default_context_metadata(kb, context_coverage=None, context_batches=None, context_strategy=None):
    total_chunks = len(kb.get("chunks", []))
    safe_batches = context_batches if isinstance(context_batches, int) and context_batches > 0 else max(1, math.ceil(total_chunks / 6) if total_chunks else 1)
    coverage = context_coverage or {}
    chunks_read = int(coverage.get("chunksRead", total_chunks) or total_chunks)
    total = int(coverage.get("totalChunks", total_chunks) or total_chunks)
    ratio = coverage.get("coverageRatio")
    if ratio is None:
        ratio = round(chunks_read / total, 3) if total else 1.0
    return {
        "contextCoverage": {
            "chunksRead": chunks_read,
            "totalChunks": total,
            "coverageRatio": float(ratio),
        },
        "contextBatches": safe_batches,
        "contextStrategy": context_strategy or "full_batch_route_summarization",
    }


def _route_step(node_id, title, stage, why_learn_now, learn_after=None, extends_to=None, branch_options=None, recommended_questions=None):
    return {
        "id": f"route-step-{stage}-{slugify_graph_name(node_id or title)}",
        "title": title,
        "nodeId": node_id,
        "stage": stage,
        "whyLearnNow": why_learn_now,
        "learnAfter": learn_after or [],
        "extendsTo": extends_to or [],
        "branchOptions": branch_options or [],
        "recommendedQuestions": recommended_questions or [],
    }


def _node_branch_option(node, fit_for, tradeoff, leads_to=None):
    complexity = (node.get("metadata") or {}).get("complexity") or {}
    return {
        "nodeId": node.get("id"),
        "title": node.get("name"),
        "fitFor": fit_for,
        "tradeoff": tradeoff,
        "complexity": complexity,
        "leadsTo": leads_to or [],
    }


def _graph_node_map(graph):
    return {node.get("id"): node for node in graph.get("nodes", []) if node.get("id")}


def _find_node(graph, preferred_names=None, preferred_types=None):
    preferred_names = preferred_names or []
    preferred_types = preferred_types or []
    nodes = graph.get("nodes", [])
    for name in preferred_names:
        for node in nodes:
            if node.get("name") == name:
                return node
    for node_type in preferred_types:
        for node in nodes:
            if node.get("type") == node_type:
                return node
    return nodes[0] if nodes else None


def _learning_route_for_algorithm(graph):
    node_map = _graph_node_map(graph)
    scenario = _find_node(graph, preferred_types=["scenario"])
    thinking = _find_node(graph, preferred_names=["静态预处理 + 常数时间查询"], preferred_types=["thinking_model"])
    solutions = [node for node in graph.get("nodes", []) if node.get("type") == "solution"]
    implementations = [node for node in graph.get("nodes", []) if node.get("type") == "implementation"]
    complexity = _find_node(graph, preferred_names=["复杂度与适用边界"], preferred_types=["complexity_boundary"])
    preferred_solution_names = ["ST表", "二维前缀和", "线段树"]
    ordered_solutions = []
    for name in preferred_solution_names:
        for node in solutions:
            if node.get("name") == name and node not in ordered_solutions:
                ordered_solutions.append(node)
    ordered_solutions.extend(node for node in solutions if node not in ordered_solutions)
    primary_solution = ordered_solutions[0] if ordered_solutions else None
    linked_implementation = None
    if primary_solution:
        for link in graph.get("links", []):
            if link.get("source") == primary_solution.get("id") and link.get("type") == "implements":
                linked_implementation = node_map.get(link.get("target"))
                if linked_implementation:
                    break
    if not linked_implementation and implementations:
        linked_implementation = implementations[0]

    branch_options = []
    for node in ordered_solutions:
        if node is primary_solution:
            continue
        if node.get("name") == "二维前缀和":
            fit_for = "静态矩形求和或子矩阵累计查询。"
            tradeoff = "查询 O(1)，但一旦频繁更新，重建代价较高。"
        elif node.get("name") == "线段树":
            fit_for = "区间高频更新或需要动态修改的场景。"
            tradeoff = "查询和更新都是 O(log N)，不如纯静态方案极致。"
        else:
            fit_for = "同类静态区间问题的替代解法。"
            tradeoff = "需要结合题目约束比较预处理成本和查询速度。"
        branch_options.append(
            _node_branch_option(
                node,
                fit_for,
                tradeoff,
                leads_to=[complexity.get("name")] if complexity else [],
            )
        )

    steps = []
    if scenario:
        steps.append(
            _route_step(
                scenario.get("id"),
                scenario.get("name"),
                1,
                "先把题目场景和输入输出目标钉住，后续选型才不会跑偏。",
                extends_to=[thinking.get("name")] if thinking else [],
                recommended_questions=[f"{scenario.get('name')} 到底在问什么？"],
            )
        )
    if thinking:
        steps.append(
            _route_step(
                thinking.get("id"),
                thinking.get("name"),
                len(steps) + 1,
                "这一层是解题思维模型，决定你接下来该从预处理、动态维护还是其他方向切入。",
                learn_after=[scenario.get("name")] if scenario else [],
                extends_to=[primary_solution.get("name")] if primary_solution else [],
                branch_options=branch_options,
                recommended_questions=["什么时候值得用预处理换查询速度？"],
            )
        )
    if primary_solution:
        steps.append(
            _route_step(
                primary_solution.get("id"),
                primary_solution.get("name"),
                len(steps) + 1,
                "先吃透一条主方案，再回头比较替代方案，学习成本最低。",
                learn_after=[thinking.get("name")] if thinking else [],
                extends_to=[linked_implementation.get("name")] if linked_implementation else ([complexity.get("name")] if complexity else []),
                recommended_questions=[f"{primary_solution.get('name')} 的查询复杂度和适用边界是什么？"],
            )
        )
    if linked_implementation:
        steps.append(
            _route_step(
                linked_implementation.get("id"),
                linked_implementation.get("name"),
                len(steps) + 1,
                "实现层会把抽象算法变成你真正能写出来和调试的代码结构。",
                learn_after=[primary_solution.get("name")] if primary_solution else [],
                extends_to=[complexity.get("name")] if complexity else [],
                recommended_questions=[f"{linked_implementation.get('name')} 需要哪些预处理细节？"],
            )
        )
    if complexity:
        steps.append(
            _route_step(
                complexity.get("id"),
                complexity.get("name"),
                len(steps) + 1,
                "最后统一比较复杂度、更新代价和适用条件，才能在题目变体里做稳定选型。",
                learn_after=[linked_implementation.get("name")] if linked_implementation else ([primary_solution.get("name")] if primary_solution else []),
                recommended_questions=["哪些情况应该从 ST 表切换到线段树？"],
            )
        )

    start_nodes = [steps[0]["nodeId"]] if steps else []
    branch_groups = []
    if branch_options and thinking:
        branch_groups.append(
            {
                "id": f"branch-{thinking.get('id')}",
                "anchorNodeId": thinking.get("id"),
                "anchorTitle": thinking.get("name"),
                "title": "同题多方案分支",
                "options": branch_options,
            }
        )
    progression_summary = "从题目场景入手，先建立预处理思维模型，再学习主方案并比较替代方案的复杂度与更新代价。"
    return steps, start_nodes, branch_groups, progression_summary


def _learning_route_for_systems(graph):
    hardware = _find_node(graph, preferred_names=["MMU"], preferred_types=["hardware"])
    kernel = _find_node(graph, preferred_names=["虚拟内存"], preferred_types=["kernel"])
    pointer = _find_node(graph, preferred_names=["C语言指针"], preferred_types=["language_abstraction", "application"])
    mechanism = _find_node(graph, preferred_names=["缺页异常"], preferred_types=["mechanism"])

    branch_options = []
    if mechanism:
        branch_options.append(
            _node_branch_option(
                mechanism,
                "理解地址访问在失配时是怎样被系统接住的。",
                "它解释的是触发链路，不是主抽象层级本身。",
            )
        )

    steps = []
    if hardware:
        steps.append(
            _route_step(
                hardware.get("id"),
                hardware.get("name"),
                1,
                "先从最底层的地址翻译硬件开始，后面的虚拟化机制才有落点。",
                extends_to=[kernel.get("name")] if kernel else [],
                recommended_questions=["MMU 到底替操作系统做了哪部分地址转换？"],
            )
        )
    if kernel:
        steps.append(
            _route_step(
                kernel.get("id"),
                kernel.get("name"),
                len(steps) + 1,
                "虚拟内存是把硬件细节抽象给进程使用的关键中层。",
                learn_after=[hardware.get("name")] if hardware else [],
                extends_to=[pointer.get("name")] if pointer else [],
                branch_options=branch_options,
                recommended_questions=["缺页异常和虚拟内存管理是怎么串起来的？"],
            )
        )
    if pointer:
        steps.append(
            _route_step(
                pointer.get("id"),
                pointer.get("name"),
                len(steps) + 1,
                "最后回到语言层，你会知道指针为什么不是悬浮概念，而是虚拟地址抽象的上层接口。",
                learn_after=[kernel.get("name")] if kernel else [],
                recommended_questions=["指针操作为什么会牵动虚拟地址空间？"],
            )
        )
    start_nodes = [steps[0]["nodeId"]] if steps else []
    branch_groups = []
    if branch_options and kernel:
        branch_groups.append(
            {
                "id": f"branch-{kernel.get('id')}",
                "anchorNodeId": kernel.get("id"),
                "anchorTitle": kernel.get("name"),
                "title": "机制延伸",
                "options": branch_options,
            }
        )
    progression_summary = "先看 MMU 这样的硬件地址翻译，再理解虚拟内存如何管理抽象，最后映射到 C 语言指针等上层概念。"
    return steps, start_nodes, branch_groups, progression_summary


def _learning_route_for_fullstack(graph):
    entry = _find_node(graph, preferred_names=["Server Component"], preferred_types=["entry_component"])
    data_access = _find_node(graph, preferred_names=["Prisma"], preferred_types=["data_access"])
    service_api = _find_node(graph, preferred_names=["Route Handler API"], preferred_types=["service_api"])
    styling = _find_node(graph, preferred_names=["Tailwind CSS"], preferred_types=["styling"])

    branch_options = []
    if service_api:
        branch_options.append(
            _node_branch_option(
                service_api,
                "需要封装服务边界、统一输入输出或复用后端逻辑时。",
                "多一层接口抽象，链路更清晰但调试路径更长。",
            )
        )
    if styling:
        branch_options.append(
            _node_branch_option(
                styling,
                "界面交付阶段需要把组件语义和视觉系统绑定起来时。",
                "它不参与数据获取，但会影响组件可复用和维护成本。",
            )
        )

    steps = []
    if entry:
        steps.append(
            _route_step(
                entry.get("id"),
                entry.get("name"),
                1,
                "先锁定页面入口组件，后面的数据流和依赖链才能顺着一个真实触发点展开。",
                extends_to=[data_access.get("name")] if data_access else [],
                branch_options=branch_options,
                recommended_questions=["这个入口组件最先依赖谁来拿数据？"],
            )
        )
    if data_access:
        steps.append(
            _route_step(
                data_access.get("id"),
                data_access.get("name"),
                len(steps) + 1,
                "数据访问层通常是最先影响功能正确性的依赖，先学它最容易建立全链路心智模型。",
                learn_after=[entry.get("name")] if entry else [],
                extends_to=[service_api.get("name")] if service_api else [],
                recommended_questions=["Prisma 在这条链路里负责什么边界？"],
            )
        )
    if service_api:
        steps.append(
            _route_step(
                service_api.get("id"),
                service_api.get("name"),
                len(steps) + 1,
                "服务接口决定数据如何被封装和暴露，是调试请求问题的关键一层。",
                learn_after=[data_access.get("name")] if data_access else [],
                extends_to=[styling.get("name")] if styling else [],
                recommended_questions=["什么时候应该让组件直接查库，什么时候通过 API？"],
            )
        )
    if styling:
        steps.append(
            _route_step(
                styling.get("id"),
                styling.get("name"),
                len(steps) + 1,
                "最后补上样式和展示层，把功能依赖和用户可见交互串成完整链路。",
                learn_after=[service_api.get("name")] if service_api else ([data_access.get("name")] if data_access else []),
                recommended_questions=["Tailwind 在这个组件体系里承担的是局部样式还是设计系统角色？"],
            )
        )
    start_nodes = [steps[0]["nodeId"]] if steps else []
    branch_groups = []
    if branch_options and entry:
        branch_groups.append(
            {
                "id": f"branch-{entry.get('id')}",
                "anchorNodeId": entry.get("id"),
                "anchorTitle": entry.get("name"),
                "title": "入口组件延伸",
                "options": branch_options,
            }
        )
    progression_summary = "从入口组件出发，先摸清数据访问，再沿着服务边界和样式依赖往外扩展，形成完整的工程数据流。"
    return steps, start_nodes, branch_groups, progression_summary


def build_learning_route(graph, kb):
    mode = graph.get("mode") or "algorithm_problem_solution"
    if mode == "systems_layered":
        return _learning_route_for_systems(graph)
    if mode == "fullstack_component_dependency":
        return _learning_route_for_fullstack(graph)
    return _learning_route_for_algorithm(graph)


def augment_graph_for_learning_route(graph, kb, context_coverage=None, context_batches=None, context_strategy=None):
    metadata = _default_context_metadata(kb, context_coverage=context_coverage, context_batches=context_batches, context_strategy=context_strategy)
    steps = graph.get("learningRoute") or []
    start_nodes = graph.get("startNodes") or []
    branch_groups = graph.get("branchGroups") or []
    progression_summary = graph.get("progressionSummary") or ""
    if not steps:
        steps, start_nodes, branch_groups, progression_summary = build_learning_route(graph, kb)
    return {
        **graph,
        "learningRoute": steps,
        "startNodes": start_nodes,
        "branchGroups": branch_groups,
        "progressionSummary": progression_summary,
        "contextCoverage": graph.get("contextCoverage") or metadata["contextCoverage"],
        "contextBatches": graph.get("contextBatches") or metadata["contextBatches"],
        "contextStrategy": graph.get("contextStrategy") or metadata["contextStrategy"],
    }


def highlight_path(graph, answer, question):
    evidence = f"{question}\n{answer.get('answer', '')}\n" + "\n".join(chunk["text"] for chunk in answer.get("retrieved", []))
    evidence_lower = evidence.lower()
    terms = set(tokenize(evidence))
    # 将查询词的同义词也加入匹配集
    expanded_terms = set(terms)
    for term in terms:
        expanded_terms.add(resolve_synonym(term))
    # 为每个同义词组构建正则模式
    synonym_patterns = []
    for canonical, aliases in SYNONYM_MAP.items():
        pattern = "|".join(re.escape(a) for a in aliases if len(a) >= 2)
        if pattern:
            synonym_patterns.append((canonical, re.compile(pattern, re.IGNORECASE)))

    node_ids = []
    for node in graph.get("nodes", []):
        name = node.get("name", "")
        name_lower = name.lower()
        # 直接匹配：节点名在 terms 中
        if name_lower in expanded_terms:
            node_ids.append(node["id"])
            continue
        # 字符串包含匹配
        if name_lower in evidence_lower:
            node_ids.append(node["id"])
            continue
        # 同义词匹配：节点名的同义词出现在证据中
        canonical = resolve_synonym(name_lower)
        if canonical != name_lower:
            for alias in SYNONYM_MAP.get(canonical, set()):
                if alias.lower() in evidence_lower:
                    node_ids.append(node["id"])
                    break
    node_ids = node_ids[:8]
    return {
        "focusNodeId": node_ids[0] if node_ids else (graph.get("nodes", [{}])[0].get("id", "") if graph.get("nodes") else ""),
        "nodeIds": node_ids,
        "linkIds": [link["id"] for link in graph.get("links", []) if link.get("source") in node_ids and link.get("target") in node_ids],
        "explanation": f"已高亮 {len(node_ids)} 个与当前问答相关的知识节点。",
    }


def generate_exercises(graph, path, count=3):
    focus = path.get("nodeIds") or [node["id"] for node in graph["nodes"]]
    nodes = [node for node in graph["nodes"] if node["id"] in focus][:count]
    return [
        {
            "id": f"target-{index + 1}",
            "nodeId": node["id"],
            "nodeName": node["name"],
            "question": f"请解释“{node['name']}”在当前资料中的作用，并写出一个引用线索。",
            "expectedKeywords": tokenize(node["name"])[:4] or [node["name"]],
        }
        for index, node in enumerate(nodes)
    ]


def grade_exercises(exercises, answers):
    feedback = []
    for exercise in exercises:
        answer_text = answers.get(exercise["id"], "")
        answer_terms = set(tokenize(answer_text))
        # 将答案词和期望词都映射到同义词标准形式
        answer_canonical = {resolve_synonym(t) for t in answer_terms}
        answer_canonical.update(answer_terms)  # 保留原始词

        matched = []
        for keyword in exercise.get("expectedKeywords", []):
            kw_canonical = resolve_synonym(keyword)
            if keyword in answer_canonical or kw_canonical in answer_canonical:
                matched.append(keyword)

        mastery = len(matched) / max(1, len(exercise.get("expectedKeywords", [])))
        # 生成反馈评语
        if not answer_text.strip():
            comment = "未作答。建议回到资料中阅读相关原文片段，再尝试作答。"
        elif mastery >= 0.7:
            comment = f"回答质量较高，覆盖了「{'、'.join(matched)}」等关键点。"
        elif mastery >= 0.35:
            missing = [k for k in exercise.get("expectedKeywords", []) if k not in matched]
            comment = f"回答部分正确，但遗漏了关键概念「{'、'.join(missing[:3])}」。建议回看资料原文。"
        else:
            comment = "回答偏离了资料核心内容，请对照原文重新组织答案。"

        feedback.append({
            "id": exercise["id"],
            "nodeId": exercise["nodeId"],
            "nodeName": exercise["nodeName"],
            "mastery": round(mastery, 2),
            "correct": mastery >= 0.35,
            "matched": matched,
            "comment": comment,
        })
    return {
        "total": len(exercises),
        "score": len([item for item in feedback if item["correct"]]),
        "weakNodeIds": [item["nodeId"] for item in feedback if item["mastery"] < 0.6],
        "nodeMastery": {item["nodeId"]: item["mastery"] for item in feedback},
        "feedback": feedback,
    }
