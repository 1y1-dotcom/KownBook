# Backward-compatible re-export facade.
# Actual implementations live in chunking.py, graph.py, and learning_route.py.

from chunking import (  # noqa: F401
    DEFAULT_CHUNK_OPTIONS,
    DEFAULT_TEXT,
    STOP_WORDS,
    answer_question,
    build_knowledge_base,
    build_semantic_knowledge_base,
    chunk_text,
    clamp,
    normalize_chunk_options,
    normalize_text,
    retrieve_chunks,
    tokenize,
)

from graph import (  # noqa: F401
    GRAPH_MODE_ALIASES,
    GRAPH_TEMPLATES,
    chunk_ids_for_aliases,
    detect_graph_mode,
    extract_graph,
    graph_template,
    graph_text_blob,
    make_graph_link,
    make_graph_node,
    slugify_graph_name,
    unique_graph_links,
    unique_graph_nodes,
)

from learning_route import (  # noqa: F401
    augment_graph_for_learning_route,
    build_learning_route,
    generate_exercises,
    grade_exercises,
    highlight_path,
)
