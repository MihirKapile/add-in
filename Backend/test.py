from optimizer.compressor import compress_chunk
from dotenv import load_dotenv
from groq import Groq
import os
load_dotenv()
chunks = [
    "LangChain is a powerful library designed to simplify building LLM-driven apps. It provides components for chains, agents, and retrieval-augmented generation workflows.",
    "Groq is a fast and efficient inference engine that integrates well with LLMs for blazing-fast response times and high-throughput applications.",
    "Chunk compression helps reduce token usage in RAG by summarizing long text while preserving semantic relevance."
]
# Dummy query
query = "Summarize this text for a knowledge base."
groq = Groq(api_key=os.getenv("GROQ_API_KEY"))
# Call the function with a high token budget to avoid pruning
results = compress_chunk(chunks, query=query, token_budget=2000, model=groq)

# Print results
print("\n=== Compressed Chunks ===")
for idx, r in enumerate(results, 1):
    print(f"\nChunk {idx}:\n{r}")
