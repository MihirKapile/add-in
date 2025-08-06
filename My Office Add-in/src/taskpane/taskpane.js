Office.onReady(() => {
    const actionButton = document.getElementById('action-button');
    const customQueryTextarea = document.getElementById('custom-query');
    const analysisStatusDiv = document.getElementById('analysis-status');
    const analysisResultsDiv = document.getElementById('analysis-results');
    const comparisonResultsDiv = document.getElementById('comparison-results');
    const analysisTabsContainer = document.querySelector('.analysis-tabs');

    async function getDocumentText() {
        return new Promise((resolve) => {
            Office.context.document.getSelectedDataAsync(Office.CoercionType.Text, (asyncResult) => {
                if (asyncResult.status === Office.AsyncResultStatus.Succeeded) {
                    resolve(asyncResult.value);
                } else {
                    console.error("Error getting document text:", asyncResult.error);
                    resolve(null);
                }
            });
        });
    }

    function parseComparisonText(text) {
        const clauses = [];
        const rawBlocks = text.split(/(?=Clause Comparison\s*\n*\s*\d+\.\s+)/).filter(block => block.trim() !== '');

        for (const block of rawBlocks) {
            if (!block.startsWith("Clause Comparison")) {
                continue;
            }

            const clause = {};
            const cleanBlock = block.replace(/^Clause Comparison\s*/, '').trim();

            const headerMatch = cleanBlock.match(/^(\d+)\.\s+(.*?)(?=\n(?:Playbook:|Document:|DocumentOriginalText:|Logic Match:|Status:|Suggested Clause if similar clause doesn't exist in the given document:|$))/s);
            clause.clause_number = headerMatch ? headerMatch[1].trim() : "Unknown";
            clause.clause_title = headerMatch ? headerMatch[2].trim() : "Unknown";

            const extractField = (fieldName) => {
                const pattern = new RegExp(`${fieldName}:\\s*([\\s\\S]*?)(?=\\n(?:Playbook:|Document:|DocumentOriginalText:|Logic Match:|Status:|Suggested Clause if similar clause doesn't exist in the given document:|$))`, 's');
                const match = cleanBlock.match(pattern);
                return match ? match[1].trim() : "";
            };

            clause.playbook = extractField("Playbook");
            clause.original = extractField("DocumentOriginalText");
            clause.suggested = extractField("Suggested Clause if similar clause doesn't exist in the given document");
            clause.logic_match = extractField("Logic Match");
            clause.status = extractField("Status");
            clause.compliant = (clause.status === "Compliant");

            clauses.push(clause);
        }
        return clauses;
    }

    function createRedlinedHtml(originalText, suggestedText) {
        originalText = originalText && originalText !== "N/A" ? originalText : "";
        suggestedText = suggestedText && suggestedText !== "N/A" ? suggestedText : "";

        if (!originalText && !suggestedText) {
            return 'No content to compare.';
        }
        if (!originalText && suggestedText) {
            return `<span class="redlined-added">${suggestedText}</span>`;
        }
        if (originalText && !suggestedText) {
            return `<span class="redlined-removed">${originalText}</span>`;
        }

        const dmp = new diff_match_patch();
        const diff = dmp.diff_main(originalText, suggestedText);
        dmp.diff_cleanupSemantic(diff);

        let html = '';
        for (let i = 0; i < diff.length; i++) {
            const op = diff[i][0];
            const text = diff[i][1];

            if (op === 1) {
                html += `<span class="redlined-added">${text}</span>`;
            } else if (op === -1) {
                html += `<span class="redlined-removed">${text}</span>`;
            } else {
                html += `<span>${text}</span>`;
            }
        }
        return html;
    }

    actionButton.addEventListener('click', async () => {
        const activeTab = analysisTabsContainer.querySelector('.analysis-tab.active');
        let action = activeTab ? activeTab.dataset.tab : null;
        let query = "";
        let endpoint = 'analyze';

        if (!action) {
            analysisStatusDiv.innerText = "Please select an analysis type.";
            analysisStatusDiv.className = "status error";
            return;
        }

        if (action === 'custom-query') {
            query = customQueryTextarea.value.trim();
            if (!query) {
                analysisStatusDiv.innerText = "Please enter a custom query.";
                analysisStatusDiv.className = "status error";
                return;
            }
        } else if (action === 'summarize') {
            endpoint = 'summarize';
            query = "Summarize this document.";
        } else if (action === 'compare') {
            endpoint = 'compare';
            query = "Compare this document with the Playbook.";
        } else {
            const predefinedQueries = {
                'contract-review': "Analyze this legal document for key terms, clauses, obligations, and risks.",
                'legal-research': "Find relevant legal cases, statutes, or precedents based on this document.",
                'risk-assessment': "Identify potential legal and commercial risks in this document.",
                'compliance-check': "Evaluate this document for compliance with relevant legal regulations.",
            };
            query = predefinedQueries[action];
        }

        analysisResultsDiv.innerHTML = "";
        comparisonResultsDiv.innerHTML = "";
        analysisStatusDiv.innerText = `Processing document for ${action.replace('-', ' ')}...`;
        analysisStatusDiv.className = "status loading";
        actionButton.disabled = true;

        try {
            const documentText = await getDocumentText();
            if (!documentText) {
                analysisStatusDiv.innerText = "Could not retrieve document text. Please ensure text is selected or the document is not empty.";
                analysisStatusDiv.className = "status error";
                actionButton.disabled = false;
                return;
            }

            const response = await fetch(`http://127.0.0.1:5000/${endpoint}`, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json'
                },
                body: JSON.stringify({
                    text: documentText,
                    analysis_type: action,
                    query: query,
                })
            });

            if (!response.ok) {
                const errorData = await response.json();
                analysisStatusDiv.innerText = `${action.replace('-', ' ')} failed: ${errorData.error || response.statusText}`;
                analysisStatusDiv.className = "status error";
                return;
            }

            const data = await response.json();

            if (endpoint === 'compare') {
                const clauses = parseComparisonText(data.results);
                let comparisonHtml = '<h3>Comparison Report:</h3>';

                if (clauses && clauses.length > 0) {
                    clauses.forEach(clause => {
                        comparisonHtml += `<div class="clause-comparison-item">`;
                        comparisonHtml += `<h4>${clause.clause_number}. ${clause.clause_title}</h4>`;
                        comparisonHtml += `<p><strong>Playbook Standard:</strong> ${clause.playbook}</p>`;

                        if (clause.original) {
                            comparisonHtml += `<p><strong>Current Document Clause:</strong> <span class="current-clause-text">${clause.original}</span></p>`;
                        } else {
                            comparisonHtml += `<p><strong>Current Document Clause:</strong> <span class="status-missing">Missing</span></p>`;
                        }

                        if (clause.suggested && clause.suggested !== "N/A" && clause.status !== "Compliant") {
                            comparisonHtml += `<p><strong>AI Suggested Revision:</strong> ${clause.suggested}</p>`;
                        }

                        if (clause.status !== "Compliant") {
                            const originalForDiff = clause.status === "Missing" ? "" : clause.original;
                            const redlinedText = createRedlinedHtml(originalForDiff, clause.suggested);
                            comparisonHtml += `<p><strong>Updated Clause (Redlined):</strong> <span class="redlined-output">${redlinedText}</span></p>`;
                        } else {
                            comparisonHtml += `<p><strong>Updated Clause (Redlined):</strong> No changes needed, clause is compliant.</p>`;
                        }

                        comparisonHtml += `<p><strong>Logic Match:</strong> ${clause.logic_match}</p>`;
                        comparisonHtml += `<p><strong>Compliance Status:</strong> <span class="status-${clause.status.toLowerCase()}">${clause.status}</span></p>`;
                        comparisonHtml += `</div>`;
                    });
                } else {
                    comparisonHtml += '<p>No comparison results found.</p>';
                }
                comparisonResultsDiv.innerHTML = comparisonHtml;
                analysisStatusDiv.innerText = "Comparison complete.";
                analysisStatusDiv.className = "status success";

            } else {
                const htmlOutput = marked.parse(data.results);
                analysisResultsDiv.innerHTML = `<h3>${action === 'summarize' ? 'Summary Results:' : 'Analysis Results:'}</h3><div class="markdown-output">${htmlOutput}</div>`;
                analysisStatusDiv.innerText = `${action.replace('-', ' ')} complete.`;
                analysisStatusDiv.className = "status success";
            }

        } catch (error) {
            analysisStatusDiv.innerText = `An error occurred during ${action.replace('-', ' ')}: ${error.message}`;
            analysisStatusDiv.className = "status error";
            console.error("Fetch/Processing error:", error);
        } finally {
            actionButton.disabled = false;
        }
    });

    analysisStatusDiv.innerText = 'Select an analysis type and click "Analyze Document".';
    analysisStatusDiv.className = 'status';
});