import sys
import os
import time
import streamlit as st
from pathlib import Path

# Add project root to path for absolute imports
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

import logging

# Initialize standard logging for the Streamlit process
logging.basicConfig(level=logging.INFO)
# Silence noisy Azure Identity logs that show failed login attempts during rotation
logging.getLogger("azure.identity").setLevel(logging.ERROR)
logging.getLogger("azure.core.pipeline.policies.http_logging_policy").setLevel(logging.ERROR)

from src.configuration.config import get_settings
from src.models import QueryRun, SearchResult, PipelineRun
from src.agents.intent_recognition_agent import IntentRecognitionAgent
from src.agents.embedding_agent import EmbeddingAgent
from src.agents.search_agent import SearchAgent
from src.agents.completion_agent import CompletionAgent
from src.agents.ingest_agent import IngestAgent
from src.orchestrator.orchestrator import OrchestrationAgent

# --- STYLING & FLAIR ---
def apply_custom_styles(theme="search"):
    if theme == "ingestion":
        bg_gradient = "linear-gradient(135deg, #064e3b 0%, #0f172a 100%)"
        title_gradient = "linear-gradient(90deg, #2dd4bf, #38bdf8)"
    else:
        bg_gradient = "linear-gradient(135deg, #0f172a 0%, #171d3d 100%)"
        title_gradient = "linear-gradient(90deg, #60a5fa, #c084fc)"

    st.markdown(f"""
    <style>
    /* Gradient Background */
    .stApp {{
        background: {bg_gradient};
        color: #e2e8f0;
    }}
    
    /* Premium Title */
    .title-text {{
        font-family: 'Outfit', sans-serif;
        background: {title_gradient};
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
        font-weight: 800;
        font-size: 3rem;
        margin-bottom: 0.5rem;
    }}
    
    /* Custom Message Bubbles */
    .agent-bubble {{
        background: rgba(255, 255, 255, 0.05);
        border-radius: 15px;
        padding: 20px;
        margin-bottom: 15px;
        border: 1px solid rgba(255, 255, 255, 0.1);
        backdrop-filter: blur(10px);
    }}
    
    /* Status Indicator Animation */
    @keyframes pulse {{
        0% {{ opacity: 1; transform: scale(1); }}
        50% {{ opacity: 0.5; transform: scale(1.05); }}
        100% {{ opacity: 1; transform: scale(1); }}
    }}
    .status-running {{
        color: #60a5fa;
        font-weight: bold;
        animation: pulse 1.5s infinite ease-in-out;
    }}
    .status-complete {{
        color: #34d399;
        font-weight: bold;
    }}
    
    /* Cite Box */
    .source-box {{
        font-size: 0.8rem;
        color: #94a3b8;
        border-left: 2px solid #6366f1;
        padding-left: 10px;
        margin-top: 5px;
    }}
    </style>
    """, unsafe_allow_html=True)

# --- CORE LOGIC ---
@st.cache_resource
def initialize_agents():
    settings = get_settings()
    # Pydantic check (ensure env is valid)
    if settings.azure_tenant_id:
        os.environ["AZURE_TENANT_ID"] = settings.azure_tenant_id
        
    embed_agent = EmbeddingAgent(settings.openai)
    return {
        "intent": IntentRecognitionAgent(settings.openai),
        "search": SearchAgent(settings.azure_search, embed_agent),
        "completion": CompletionAgent(settings.openai),
        "orchestrator": OrchestrationAgent(settings),
        "ingest": IngestAgent(settings.azure_storage)
    }

def run_rag_pipeline(prompt, top_n, agents):
    query_run = QueryRun(original_prompt=prompt)
    
    # 1. Intent Recognition
    t = query_run.start_step("Intent Recognition")
    status_placeholder.markdown(f"<span class='status-running'>🧠 Recognizing Intent...</span>", unsafe_allow_html=True)
    query_run.intent = agents["intent"].refine(prompt)
    t.complete()
    
    # 2. Search
    t = query_run.start_step("Similarity Search")
    status_placeholder.markdown(f"<span class='status-running'>🔍 Searching Knowledge Base (Top {top_n})...</span>", unsafe_allow_html=True)
    query_run.search_results = agents["search"].execute_search(query_run.intent, top_n=top_n)
    t.complete()
    
    # 3. Completion
    t = query_run.start_step("Synthesis")
    status_placeholder.markdown(f"<span class='status-running'>✍️ Synthesizing Completion...</span>", unsafe_allow_html=True)
    query_run.completion = agents["completion"].synthesize(prompt, query_run.search_results)
    t.complete()
    
    status_placeholder.markdown(f"<span class='status-complete'>✅ Pipeline Complete</span>", unsafe_allow_html=True)
    return query_run

# --- SCREEN COMPONENTS ---
def render_search_screen(agents):
    st.markdown("<h1 class='title-text'>AgenticIQ Search</h1>", unsafe_allow_html=True)
    st.markdown("##### Query your knowledge base enriched with model parametric data.")
    
    query_input = st.text_input("Ask a question:", placeholder="e.g., What are our data retention policies?")
    
    global status_placeholder
    status_placeholder = st.empty()
    
    if query_input:
        with st.spinner("Processing..."):
            run_data = run_rag_pipeline(query_input, st.session_state.top_n, agents)
            st.session_state["latest_completion"] = run_data.completion
            
        # Display Results
        st.divider()
        
        col1, col2 = st.columns([2, 1])
        
        with col1:
            header_col, action_col = st.columns([15, 1])
            with header_col:
                st.markdown("### 📝 Completion")
            with action_col:
                with st.popover("⋮", help="Copy Markdown"):
                    st.markdown("### 📋 Copy Content")
                    st.code(run_data.completion, language="markdown")
                    st.info("Hover and click the icon to copy.")

            st.markdown(f"<div class='agent-bubble'>{run_data.completion}</div>", unsafe_allow_html=True)
            
        with col2:
            st.markdown("### 📚 Sources")
            if not run_data.search_results:
                st.info("No direct sources found in the knowledge base.")
            else:
                for i, res in enumerate(run_data.search_results):
                    display_label = res.heading.lstrip('#').strip() if res.heading else res.title
                    
                    if len(display_label) > 50:
                        display_label = display_label[:47] + "..."
                    
                    with st.expander(f"[{i+1}] {display_label}"):
                        st.markdown(f"**Document:** {res.title}")
                        st.markdown(f"**Score:** {res.score:.4f}")
                        st.markdown(f"**Author:** {res.author}")
                        st.markdown(f"**Content Snippet:**\n\n{res.content[:300]}...")
                        if res.source_url:
                            st.link_button("View Document", res.source_url)

        # Update Telemetry in Sidebar
        st.session_state["latest_traces"] = run_data.traces
    else:
        st.info("Enter a prompt above to begin the Agentic search flow.")

def render_ingestion_screen(agents):
    st.markdown("<h1 class='title-text'>Document Ingestion</h1>", unsafe_allow_html=True)
    st.markdown("##### Upload markdown files to the landing zone and trigger the indexing pipeline.")
    
    uploaded_files = st.file_uploader(
        "Select Markdown files", 
        type=["md"], 
        accept_multiple_files=True,
        help="Search your local hard-drive and select 1 or more files."
    )
    
    if uploaded_files:
        st.info(f"Selected {len(uploaded_files)} files.")
        if st.button("🚀 Index Documents", type="primary"):
            progress_bar = st.progress(0)
            status_text = st.empty()
            
            for i, uploaded_file in enumerate(uploaded_files):
                filename = uploaded_file.name
                status_text.markdown(f"Processing: **{filename}** ({i+1}/{len(uploaded_files)})")
                
                try:
                    # 1. Upload to 'ingest' folder
                    content = uploaded_file.read()
                    source_path = agents["ingest"].upload(filename, content)
                    
                    # 2. Run Pipeline
                    with st.status(f"Pipeline for {filename}...", expanded=False) as status:
                        pipeline_run = agents["orchestrator"].run(source_path)
                        
                        for trace in pipeline_run.traces:
                            st.write(f"**{trace.name}**: {trace.status} ({trace.duration_ms:.0f}ms)")
                        
                        if pipeline_run.status == "completed":
                            status.update(label=f"✅ {filename} Indexed", state="complete", expanded=False)
                        else:
                            status.update(label=f"❌ {filename} Failed", state="error", expanded=True)
                
                except Exception as e:
                    st.error(f"Error processing {filename}: {str(e)}")
                
                # Update progress
                progress_bar.progress((i + 1) / len(uploaded_files))
            
            status_text.success("Ingestion task finished.")
    else:
        st.info("Browse and select files to begin.")

# --- UI APP ---
st.set_page_config(page_title="AgenticIQ", page_icon="🕵️", layout="wide")

if "top_n" not in st.session_state:
    st.session_state.top_n = 5

agents = initialize_agents()

# Sidebar for navigation and controls
with st.sidebar:
    st.image("https://img.icons8.com/parakeet/96/artificial-intelligence.png")
    st.markdown("### Navigation")
    screen = st.radio("Go to", ["Search", "Ingestion"])
    
    st.divider()
    
    if screen == "Search":
        st.markdown("### Search Configuration")
        st.session_state.top_n = st.slider("Results to Fetch (Top-N)", min_value=1, max_value=20, value=st.session_state.top_n)
    
    st.divider()
    st.markdown("### Telemetry")
    if "latest_traces" in st.session_state:
        for trace in st.session_state["latest_traces"]:
            st.write(f"**{trace.name}**: {trace.duration_ms:.0f}ms")
    else:
        st.write("No active session data.")

# Apply Theme based on Screen
apply_custom_styles(theme=screen.lower())

# Main Screen Router
if screen == "Search":
    render_search_screen(agents)
elif screen == "Ingestion":
    render_ingestion_screen(agents)
