
# AI Legal Assistant – Microsoft Word Add-in

AI Legal Assistant is a Microsoft Word add-in that brings powerful AI-driven contract analysis directly into your document editing workflow. It helps legal professionals, compliance teams, and business users analyze legal documents faster, smarter, and more accurately — without leaving Word.

## Features

* **Clause-by-Clause Summarization** – Automatically break down lengthy legal contracts into clear, structured summaries.
* **Risk Analysis** – Identify high-risk clauses and potential compliance issues.
* **Compliance Validation** – Cross-check clauses against internal policies or regulatory requirements.
* **Redline Comparison** – Highlight differences between document versions.
* **Legal Research Assistant** – Retrieve supporting legal references and case law.

## How It Works

1. **Install the Add-in** in Microsoft Word.
2. **Open a Legal Document** in `.docx` format.
3. **Select an AI Action** (e.g., Summarize, Analyze Risk, Compare Versions).
4. **Review Structured Output** in a side panel, with highlights and suggested edits.
5. **Iterate & Finalize** without leaving Word.

## Tech Stack

* **Frontend:** Office.js, HTML, CSS, JavaScript
* **Backend:** Python (Flask), LangChain
* **LLM Provider:** Groq (Llama models)
* **Database:** Pinecone for document embeddings
* **Integration:** Microsoft Office Add-in Office.JS

## Installation

1. Clone the repository:

   ```bash
   git clone https://github.com/yourusername/ai-legal-assistant-word-addin.git
   ```
2. Navigate to My Office Add-in Folder
   ```bash
   cd My Office Add-in
   ```
3. Install dependencies:

   ```bash
   npm install
   ```
4. Start the add-in locally:

   ```bash
   npm start
   ```
   
5. In another Terminal :
   Navigate to the Backend folder
   ```bash
   cd Backend
   ```
7. Start the backend

   ```bash
   python app.py
   ```
   

## Usage Example

* Open a contract in Word.
* Select **"Clause-by-Clause Summary"** from the AI panel.
* Review each clause’s simplified explanation.
* Use **Risk Analysis** to identify potential legal pitfalls.
* Accept or reject AI suggestions.

## Future Improvements

* Multi-language support for contracts.
* Integration with e-signature platforms.
* Batch processing for multiple documents.
* Advanced negotiation assistant mode.

