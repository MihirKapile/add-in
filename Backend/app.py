import os
import tempfile
from flask import Flask, request, jsonify
from flask_cors import CORS
from dotenv import load_dotenv
from agno.agent import Agent
from agno.models.groq import Groq
from agno.embedder.sentence_transformer import SentenceTransformerEmbedder
from agno.tools.duckduckgo import DuckDuckGoTools
from agno.knowledge.pdf import PDFKnowledgeBase, PDFReader
from agno.vectordb.lancedb import LanceDb
import re
from agno.vectordb.pineconedb import PineconeDb
from agno.document.chunking.document import DocumentChunking

load_dotenv()

app = Flask(__name__)
CORS(app)
app.secret_key = os.urandom(24)


vector_db = PineconeDb(
    name="legal-assistant",
    dimension=384,
    metric="cosine",
    spec={"serverless": {"cloud": "aws", "region": "us-east-1"}},
    api_key=os.getenv("PINECONE_API_KEY"),
    use_hybrid_search=True,
    hybrid_alpha=0.5,
    embedder=SentenceTransformerEmbedder()
)

PLAYBOOK = {
    "1. Payment Terms": "The Client shall make full payment within 30 (thirty) days from the date of delivery. Invoices shall be deemed accepted unless disputed within 7 days of receipt.",
    "2. Warranty": "The Supplier warrants that the items are new, of merchantable quality, and free from defects in workmanship and materials for a period of 12 months from the date of delivery. This warranty does not apply to damages resulting from misuse, alteration, or normal wear and tear.",
    "3. Force Majeure": "Neither party shall be held liable for any failure or delay in performance under this Agreement due to acts of God, war, terrorism, civil unrest, government actions, labor strikes, or any other causes beyond their reasonable control. The affected party shall promptly notify the other and take reasonable steps to mitigate the effects."
}

@app.route('/summarize', methods=['POST'])
def summarize_document():
    groq_api_key = os.getenv("GROQ_API_KEY")
    if not groq_api_key:
        return jsonify({"error": "GROQ_API_KEY not set in environment."}), 401

    data = request.get_json()
    if not data or 'text' not in data:
        return jsonify({"error": "Missing 'text' in request body."}), 400

    document_text = data['text']

    try:
        document_summarizer = Agent(
            name="DocumentSummarizer",
            model=Groq(id="meta-llama/llama-4-scout-17b-16e-instruct"),
            description="Summarizes legal document text concisely.",
            instructions=[
                "You will be given text from a legal document.",
                "Generate a concise summary focusing on the document's main purpose, key sections/clauses mentioned, core obligations of the parties, and any defined terms or critical definitions.",
                "Keep the summary brief and to the point.",
                "Do not add opinions or analysis, strictly summarize the provided text."
            ],
            knowledge=None,
            tools=[],
            show_tool_calls=False,
            markdown=True
        )

        summary = document_summarizer.run(document_text)

        return jsonify({'results': summary.content if summary.content else "No summary generated."}), 200

    except Exception as e:
        return jsonify({"error": str(e)}), 500



@app.route('/analyze', methods=['POST'])
def analyze_document():
    groq_api_key = os.getenv("GROQ_API_KEY")
    if not groq_api_key:
        return jsonify({"error": "GROQ_API_KEY not set in environment."}), 401

    data = request.get_json()
    if not data or 'text' not in data:
        return jsonify({"error": "Missing 'text' in request body."}), 400

    document_text = data['text']
    analysis_type = data.get('analysis_type', 'contract-review')
    custom_query = data.get('query', '')

    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as temp_file:
            from reportlab.pdfgen import canvas
            c = canvas.Canvas(temp_file.name)
            textobject = c.beginText()
            textobject.textLines(document_text)
            c.drawText(textobject)
            c.save()
            temp_path = temp_file.name

        knowledge_base = PDFKnowledgeBase(
            path=temp_path,
            vector_db=vector_db,
            reader=PDFReader(),
            chunking_strategy=DocumentChunking(chunk_size=1000, overlap=200)
        )
        knowledge_base.load(recreate=True, upsert=True)

        legal_researcher = Agent(
            name="LegalAdvisor",
            model=Groq(id="gemma2-9b-it"),
            knowledge=knowledge_base,
            search_knowledge=True,
            description="Legal Researcher AI - Finds and cites relevant legal cases, regulations, and precedents using all data in the knowledge base.",
            instructions=[
                "Extract all available data from the knowledge base and search for legal cases, regulations, and citations related to the user's query.",
                "If needed, use DuckDuckGo for additional legal references AFTER checking the knowledge base.",
                "Always provide source references (e.g., document sections, case names, URLs) in your answers."
            ],
            tools=[DuckDuckGoTools()],
            show_tool_calls=True,
            markdown=True
        )

        contract_analyst = Agent(
            name="ContractAnalyst",
            model=Groq(id="meta-llama/llama-4-scout-17b-16e-instruct"),
            knowledge=knowledge_base,
            search_knowledge=True,
            description="Contract Analyst AI - Reviews contracts and identifies key clauses, risks, and obligations using the full document data.",
            instructions=[
                "Extract all available data from the knowledge base related to the user's query.",
                "Analyze the contract for key clauses (e.g., termination, liability, payment), obligations, potential ambiguities, and risks.",
                "Reference specific sections or clauses from the document where possible."
            ],
            show_tool_calls=True,
            markdown=True
        )

        legal_strategist = Agent(
            name="LegalStrategist",
            model=Groq(id="gemma2-9b-it"),
            knowledge=knowledge_base,
            search_knowledge=True,
            description="Legal Strategist AI - Provides comprehensive risk assessment and strategic recommendations based on all the available data from the contract.",
            instructions=[
                "Using all data from the knowledge base relevant to the user's query, assess the contract for legal risks and opportunities.",
                "Provide actionable recommendations, suggest alternate clauses if applicable, and ensure compliance with applicable laws based on the provided text.",
                "Clearly explain the reasoning behind recommendations."
            ],
            show_tool_calls=True,
            markdown=True
        )

        team_lead = Agent(
            name="TeamLead",
            model=Groq(id="meta-llama/llama-4-scout-17b-16e-instruct"),
            description="Team Lead AI - Integrates responses from the Legal Researcher, Contract Analyst, and Legal Strategist into a comprehensive report.",
            instructions=[
                "Combine and synthesize all insights provided by the Legal Researcher, Contract Analyst, and Legal Strategist.",
                "Structure the final output as a coherent legal analysis report.",
                "Ensure the report addresses the user's original query comprehensively.",
                "Include references to relevant sections from the document as provided by the other agents.",
                "Avoid redundancy and present the information clearly and concisely."
            ],
            knowledge=None,
            search_knowledge=False,
            show_tool_calls=True,
            markdown=True
        )
        query = custom_query
        if not query:
            predefined_queries = {
                "Contract Review": (
                    "Analyze this legal document from the knowledge base."
                    "Identify and detail key terms, clauses (like termination, liability, payment, confidentiality), parties' obligations, and potential risks or ambiguities."
                ),
                "Legal Research": (
                    "Based on the content of the document in the knowledge base, find relevant legal cases, statutes, or precedents. "
                    "Focus on aspects mentioned in the document (e.g., specific clauses, jurisdiction if mentioned). Provide detailed references and sources if possible."
                ),
                "Risk Assessment": (
                    "Extract data from the knowledge base for this document. Identify potential legal and commercial risks for the parties involved. "
                    "Detail specific risk areas (e.g., liability exposure, termination conditions, IP rights) and suggest alternative clauses in legal language."
                ),
                "Compliance Check": (
                    "Evaluate the document in the knowledge base for compliance with common legal regulations or standards relevant to its subject matter (e.g., data privacy if applicable, standard contract terms). "
                    "Highlight any areas of potential non-compliance or concern based on the text, and suggest corrective actions or clauses if possible."
                )
            }
            query = predefined_queries.get(analysis_type, "Analyze this legal document.")

        research_response = legal_researcher.run(query)
        contract_response = contract_analyst.run(query)
        strategy_response = legal_strategist.run(query)

        final_response = team_lead.run(
            f"Original Query: {query}\n\n"
            f"Integrate the following insights gathered using the contract data:\n\n"
            f"--- Legal Researcher Insights ---\n{research_response}\n\n"
            f"--- Contract Analyst Insights ---\n{contract_response}\n\n"
            f"--- Legal Strategist Insights ---\n{strategy_response}\n\n"
            "Provide a structured legal analysis report addressing the original query, including key terms, obligations, risks, and recommendations, with references to the document sections where available."
        )

        return jsonify({
            "results": final_response.content if final_response.content else "No analysis generated."
        }), 200

    except Exception as e:
        return jsonify({"error": str(e)}), 500
    finally:
        if 'temp_path' in locals() and os.path.exists(temp_path):
            os.unlink(temp_path)

# @app.route('/compare', methods=['POST'])
# def compare_to_playbook():
#     groq_api_key = os.getenv("GROQ_API_KEY")
#     if not groq_api_key:
#         return jsonify({"error": "GROQ_API_KEY not set in environment."}), 401

#     data = request.get_json()
#     if not data or 'text' not in data:
#         return jsonify({"error": "Missing 'text' parameter in request body"}), 400

#     document_text = data['text']

#     try:
#         comparison_agent = Agent(
#             name="ContractPlaybookComparator",
#             model=Groq(id="meta-llama/llama-4-scout-17b-16e-instruct", api_key=groq_api_key),
#             description="Compares a legal document to a standard playbook and identifies missing or non-compliant clauses based on percentage match of clause logic.",
#             instructions=[
#                 "You will be given a legal document and a playbook outlining standard clauses.",
#                 "Compare the document to the playbook clause by clause.",
#                 "For each clause in the playbook, identify the corresponding clause in the legal document.",
#                 "If a similar clause is found, analyze the logic and key terms to determine the percentage of match with the playbook clause.",
#                 "If no similar clause is found, the percentage match is 0%.",
#                 "A clause is considered 'Compliant' if the percentage match is 80% or higher; otherwise, it is 'Non-Compliant'. If a clause is not found, the status is 'Missing'.",
#                 "If a clause is 'Missing', draft a concise, legally sound clause (2-3 sentences) for that specific point that aligns with the playbook's intent, and provide it as 'Suggested Clause if similar clause doesn't exist in the given document: [Your drafted clause]'.",
#                 "If a clause is 'Non-Compliant', draft a concise, legally sound suggested revision for that specific point (2-3 sentences) that aligns with the playbook's intent, and provide it as 'Suggested Clause if similar clause doesn't exist in the given document: [Your drafted clause]'.",
#                 "Present your comparison in the following exact format for each clause:",
#                 "Clause Comparison",
#                 "{{Clause Number}}. {{Clause Title}}",
#                 "Playbook: {{The exact wording of the clause from the playbook}}",
#                 "Document: {{The exact wording of the corresponding clause from the document, or 'Missing' if not found}}",
#                 # Crucial for redlining: providing the *original* text found in the document
#                 "DocumentOriginalText: {{The exact wording of the corresponding clause from the document for precise targeting, if status is not 'Missing', otherwise 'N/A'}}",
#                 "Logic Match: {{Percentage of logic and key term match (e.g., 90%)}}",
#                 "Status: {{'Compliant' if the logic match is >= 80%, 'Non-Compliant' if < 80% and clause is present, or 'Missing' if the clause is absent}}",
#                 "Suggested Clause if similar clause doesn't exist in the given document: {{Proposed text for a missing or revised clause, ensure this field is ALWAYS present and filled if status is 'Missing' or 'Non-Compliant', otherwise 'N/A'}}",
#                 "Focus on key terms, obligations, and legal requirements when assessing the logic match.",
#                 "If a clause is present but worded differently, provide the document's wording and the percentage match.",
#                 "Do not add any clauses to the document or rewrite it. Simply report on the comparison.",
#                 "Do not mention if a clause is present in the document but not in the playbook.",
#                 "The playbook is as follows:\n" + str(PLAYBOOK) # Convert PLAYBOOK dict to string
#             ],
#             knowledge=None,
#             search_knowledge=False,
#             tools=[],
#             show_tool_calls=False,
#             markdown=True
#         )

#         comparison_result = comparison_agent.run(document_text)

#         if not comparison_result.content:
#             return jsonify({"error": "Comparison failed to generate results."}), 500

#         comparison_results_text = comparison_result.content

#         email_drafter_agent = Agent(
#             name="AgreementRevisionEmailDrafter",
#             model=Groq(id="gemma2-9b-it", api_key=groq_api_key),
#             description="Drafts a professional email to a supplier proposing revisions to an agreement based on comparison results.",
#             instructions=[
#                 "You will be given the plain text results of a comparison between a legal document and internal policies (formatted as provided by the comparison process).",
#                 "Your task is to draft a polite and professional email to the supplier proposing revisions to specific clauses identified in the comparison if there are clauses which are non-compliant or missing. Otherwise, generate a positive email accepting the Contract.",
#                 "Do NOT mention the 'playbook' or state that the agreement is 'non-compliant' or 'deviates'.",
#                 "Instead, phrase the requests as seeking revisions 'to better align with our internal policies' or proposing a specific change.",
#                 "Follow this exact structure and tone:",
#                 "Dear [Recipient's Name],",
#                 "\n\nI hope this message finds you well.",
#                 "\n\nWith reference to [Agreement Reference], we have reviewed the document and would like to propose a few adjustments to better align with our internal policies, or acknowledge full acceptance.",
#                 "\n\n[List of Clauses and Requested Revisions based on comparison results - ONLY for 'Missing' or 'Non-Compliant' clauses. If all are compliant, state 'We are pleased to confirm that the agreement aligns well with our requirements.']",
#                 "\n\nWe believe these adjustments will help strengthen our collaboration and create a more flexible and sustainable working relationship.",
#                 "\n\nKindly review and confirm your acceptance of these revised terms at your earliest convenience.",
#                 "\n\nThank you for your understanding and continued support.",
#                 "\n\nWarm regards,",
#                 "\n[Your Full Name]",
#                 "\n\n--- Parsing and Drafting Instructions ---",
#                 "Analyze the input comparison text. Identify sections for each 'Clause Comparison'.",
#                 "For each clause, check the 'Status'. Process only clauses where the Status is 'Missing' or 'Non-Compliant'.",
#                 "If ALL clauses are 'Compliant', generate the positive acceptance email, ignoring the list of revisions.",
#                 "For each 'Missing' or 'Non-Compliant' clause:",
#                 "- Extract the 'Clause Title' (e.g., 'Payment Terms', 'Warranty', 'Force Majeure').",
#                 "- Use the text from 'Suggested Clause if similar clause doesn't exist in the given document' for the proposed revision.",
#                 "- Create a bullet point or numbered list item for each clause needing revision in the format 'Clause Title – [Proposed revision text based on 'Suggested Clause...']'.",
#                 "Ensure the overall tone of the email is constructive and collaborative.",
#                 "Generate ONLY the full email text, nothing else (no markdown, no extra commentary before or after)."
#             ],
#             knowledge=None,
#             search_knowledge=False,
#             tools=[],
#             show_tool_calls=False,
#             markdown=False
#         )

#         email_prompt = f"""
# Draft an email based on the comparison results.

# Comparison Results:
# ---START COMPARISON RESULTS---
# {comparison_results_text}
# ---END COMPARISON RESULTS---

# Generate the email strictly following the format and instructions provided in my system instructions, incorporating the details from the comparison results for 'Missing' or 'Non-Compliant' clauses, and using the specified placeholders for names and agreement reference.
# """
#         email_draft_response = email_drafter_agent.run(email_prompt)

#         email_draft_content = email_draft_response.content

#         combined_results = (
#             "--- Contract Comparison Results ---\n\n"
#             f"{comparison_results_text}\n\n"
#             "--- Draft Email for Supplier Revisions ---\n\n"
#             f"{email_draft_content}"
#         )

#         return jsonify({"results": combined_results if combined_results else "No output generated."}), 200

#     except Exception as e:
#         app.logger.error(f"Error during comparison: {e}", exc_info=True)
#         return jsonify({"error": str(e)}), 500


#     except Exception as e:
#         return jsonify({"error": str(e)}), 500

def parse_comparison_text(text):
    clauses = []
    blocks = re.split(r"(?=Clause Comparison)", text, flags=re.IGNORECASE)
    blocks = [block.strip() for block in blocks if block.strip().startswith("Clause Comparison")]

    for block in blocks:
        clause = {}
        clean_block = block.replace("Clause Comparison", "", 1).strip()
        header_match = re.match(r"^(\d+)\.\s+(.*?)(?=\n(?:Playbook:|Document:|DocumentOriginalText:|Logic Match:|Status:|Suggested Clause if similar clause doesn't exist in the given document:|$))", clean_block, re.DOTALL | re.IGNORECASE)
        if header_match:
            clause['clause_number'] = header_match.group(1).strip()
            clause['clause_title'] = header_match.group(2).strip()
        else:
            clause['clause_number'] = "Unknown"
            clause['clause_title'] = "Unknown"

        def extract_and_clean_field(field_name_prefix):
            pattern = rf"{re.escape(field_name_prefix)}:\s*([\\s\\S]*?)(?=\n(?:Playbook:|Document:|DocumentOriginalText:|Logic Match:|Status:|Suggested Clause if similar clause doesn't exist in the given document:|$))"
            match = re.search(pattern, clean_block, re.DOTALL)
            value = match.group(1).strip() if match else ""
            value = value.replace('**', '').strip()
            return value

        clause['playbook'] = extract_and_clean_field("Playbook")
        clause['original'] = extract_and_clean_field("DocumentOriginalText")

        suggested_raw = extract_and_clean_field("Suggested Clause if similar clause doesn't exist in the given document")
        clause['suggested'] = suggested_raw if suggested_raw else "N/A"

        clause['logic_match'] = extract_and_clean_field("Logic Match")
        clause['status'] = extract_and_clean_field("Status")
        clause['compliant'] = (clause['status'].lower() == "compliant")

        clauses.append(clause)
    return clauses


@app.route('/compare', methods=['POST'])
def compare_to_playbook():
    groq_api_key = os.getenv("GROQ_API_KEY")
    if not groq_api_key:
        return jsonify({"error": "GROQ_API_KEY not set in environment."}), 401

    data = request.get_json()
    if not data or 'text' not in data:
        return jsonify({"error": "Missing 'text' parameter in request body"}), 400

    document_text = data['text']

    try:
        comparison_agent = Agent(
            name="ContractPlaybookComparator",
            model=Groq(id="meta-llama/llama-4-scout-17b-16e-instruct", api_key=groq_api_key),
            description="Compares a legal document to a standard playbook and identifies missing or non-compliant clauses based on percentage match of clause logic.",
            instructions=[
                "You will be given a legal document and a playbook outlining standard clauses.",
                "Your output MUST be a plain text report, following the exact format specified below.",
                "DO NOT output JSON, Python lists, or any other structured data. ONLY plain text.",
                "Compare the document to the playbook clause by clause.",
                "For each clause in the playbook, identify the corresponding clause in the legal document.",
                "If a similar clause is found, analyze the logic and key terms to determine the percentage of match with the playbook clause.",
                "If no similar clause is found, the percentage match is 0%.",
                "A clause is considered 'Compliant' if the percentage match is 80% or higher; otherwise, it is 'Non-Compliant'. If a clause is not found, the status is 'Missing'.",
                "If a clause is 'Missing', draft a concise, legally sound clause (2-3 sentences) for that specific point that aligns with the playbook's intent, and provide it as 'Suggested Clause if similar clause doesn't exist in the given document: [Your drafted clause]'.",
                "If a clause is 'Non-Compliant', draft a concise, legally sound suggested revision for that specific point (2-3 sentences) that aligns with the playbook's intent, and provide it as 'Suggested Clause if similar clause doesn't exist in the given document: [Your drafted clause]'.",
                "Present your comparison in the following exact multi-line, plain text format for each clause. Ensure there is a blank line between each clause comparison block:",
                "Clause Comparison",
                "{{Clause Number}}. {{Clause Title}}",
                "Playbook: {{The exact wording of the clause from the playbook}}",
                "Document: {{The exact wording of the corresponding clause from the document, or 'Missing' if not found}}",
                "DocumentOriginalText: {{The exact wording of the corresponding clause from the document for precise targeting, if status is not 'Missing', otherwise 'N/A'}}",
                "Logic Match: {{Percentage of logic and key term match (e.g., 90%)}}",
                "Status: {{'Compliant' if the logic match is >= 80%, 'Non-Compliant' if < 80% and clause is present, or 'Missing' if the clause is absent}}",
                "Suggested Clause if similar clause doesn't exist in the given document: {{Proposed text for a missing or revised clause, ensure this field is ALWAYS present and filled if status is 'Missing' or 'Non-Compliant', otherwise 'N/A'}}",
                "Focus on key terms, obligations, and legal requirements when assessing the logic match.",
                "If a clause is present but worded differently, provide the document's wording and the percentage match.",
                "Do not add any clauses to the document or rewrite it. Simply report on the comparison.",
                "Do not mention if a clause is present in the document but not in the playbook.",
                "The playbook is as follows:\n" + str(PLAYBOOK)
            ],
            knowledge=None,
            search_knowledge=False,
            tools=[],
            show_tool_calls=False,
            markdown=True
        )

        comparison_result = comparison_agent.run(document_text)

        if not comparison_result.content:
            return jsonify({"error": "Comparison failed to generate results."}), 500

        comparison_results_text = comparison_result.content
        print(comparison_results_text)
        # Parse the text output into structured JSON for frontend redlining
        clauses_list = parse_comparison_text(comparison_results_text)
        #print(clauses_list)
        # Return structured JSON with clause details
        return jsonify({"results": clauses_list}), 200

    except Exception as e:
        app.logger.error(f"Error during comparison: {e}", exc_info=True)
        return jsonify({"error": str(e)}), 500

if __name__ == '__main__':
    app.run(debug=True)