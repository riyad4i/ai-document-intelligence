
import { useEffect, useRef, useState } from "react";
import "./App.css";

const API = "http://127.0.0.1:8001";

function getErrorMessage(data, fallback = "Something went wrong.") {
  if (typeof data?.detail === "string") return data.detail;
  if (Array.isArray(data?.detail)) {
    return data.detail.map((item) => item.msg || JSON.stringify(item)).join(", ");
  }
  if (typeof data?.message === "string") return data.message;
  return fallback;
}

async function fetchJSON(url, options = {}) {
  const response = await fetch(url, options);

  let data;
  try {
    data = await response.json();
  } catch {
    data = {};
  }

  if (!response.ok) {
    throw new Error(getErrorMessage(data, `Request failed (${response.status}).`));
  }

  return data;
}

function App() {
  const [documents, setDocuments] = useState([]);
  const [selected, setSelected] = useState(null);
  const [result, setResult] = useState(null);
  const [query, setQuery] = useState("");
  const [semanticQuery, setSemanticQuery] = useState("");
  const [searchResults, setSearchResults] = useState([]);
  const [semanticResults, setSemanticResults] = useState([]);
  const [corrections, setCorrections] = useState({});
  const [savedCorrections, setSavedCorrections] = useState({});
  const [loading, setLoading] = useState(false);
  const [resultLoading, setResultLoading] = useState(false);
  const [message, setMessage] = useState("");
  const [detailError, setDetailError] = useState("");
  const [activeTab, setActiveTab] = useState("documents");
  const fileInput = useRef(null);

  // Load saved documents from PostgreSQL
  const loadDocuments = async () => {
    try {
      const data = await fetchJSON(`${API}/documents/`);

      const loadedDocuments = (data.results || []).map((doc) => ({
        id: doc.id,
        filename: doc.filename,
        status: doc.status,
        error_message: doc.error_message || null,
      }));

      setDocuments(loadedDocuments);

      // Keep selected document information synchronized
      setSelected((current) => {
        if (!current) return current;

        return (
          loadedDocuments.find((doc) => doc.id === current.id) ||
          current
        );
      });
    } catch (error) {
      setMessage(error.message);
    }
  };

  useEffect(() => {
    loadDocuments();

    const timer = setInterval(loadDocuments, 10000);
    return () => clearInterval(timer);
  }, []);

  // Upload multiple documents
  const uploadFiles = async (files) => {
    if (!files.length) return;

    setLoading(true);
    setMessage("Uploading documents...");

    const errors = [];

    try {
      for (const file of files) {
        const formData = new FormData();
        formData.append("file", file);

        try {
          await fetchJSON(`${API}/documents/upload`, {
            method: "POST",
            body: formData,
          });
        } catch (error) {
          errors.push(`${file.name}: ${error.message}`);
        }
      }

      await loadDocuments();

      setMessage(
        errors.length
          ? errors.join(" | ")
          : "Documents uploaded successfully."
      );
    } finally {
      setLoading(false);
    }
  };

  // Refresh document processing status
  const checkStatus = async (document) => {
    try {
      const data = await fetchJSON(
        `${API}/documents/${document.id}/status`
      );

      const updatedDocument = {
        ...document,
        status: data.status,
        error_message: data.error_message || null,
      };

      setDocuments((prev) =>
        prev.map((item) =>
          item.id === document.id ? updatedDocument : item
        )
      );

      setSelected((current) =>
        current?.id === document.id ? updatedDocument : current
      );

      setMessage(`Document status: ${data.status}`);
    } catch (error) {
      setMessage(error.message);
    }
  };

  // Open document and display its result or processing error
  const openDocument = async (document) => {
    setSelected(document);
    setResult(null);
    setCorrections({});
    setSavedCorrections({});
    setDetailError("");
    setMessage("");
    setActiveTab("documents");

    if (document.status === "failed") {
      setDetailError(
        document.error_message ||
        "Document processing failed. No extracted result is available."
      );
      return;
    }

    if (document.status !== "completed") {
      setDetailError(
        `Document is currently ${document.status}. Please wait until processing is completed.`
      );
      return;
    }

    setResultLoading(true);

    try {
      const data = await fetchJSON(
        `${API}/documents/${document.id}/result`
      );

      setResult(data);
      setSavedCorrections(data.corrections || {});
    } catch (error) {
      setDetailError(error.message);
    } finally {
      setResultLoading(false);
    }
  };

  // Keyword search
  const searchDocuments = async (event) => {
    event.preventDefault();

    if (!query.trim()) return;

    setLoading(true);
    setMessage("");

    try {
      const data = await fetchJSON(
        `${API}/documents/search?q=${encodeURIComponent(query)}`
      );

      setSearchResults(data.results || []);

      if (!data.results?.length) {
        setMessage("No matching documents found.");
      }
    } catch (error) {
      setMessage(error.message);
    } finally {
      setLoading(false);
    }
  };

  // Semantic search
  const runSemanticSearch = async (event) => {
    event.preventDefault();

    if (!semanticQuery.trim()) return;

    setLoading(true);
    setMessage("");

    try {
      const data = await fetchJSON(
        `${API}/documents/semantic-search?q=${encodeURIComponent(
          semanticQuery
        )}&limit=10`
      );

      setSemanticResults(data.results || []);

      if (!data.results?.length) {
        setMessage("No semantically similar documents found.");
      }
    } catch (error) {
      setMessage(error.message);
    } finally {
      setLoading(false);
    }
  };

  // Save manual corrections
  const saveCorrections = async () => {
    if (!selected || !Object.keys(corrections).length) return;

    setLoading(true);

    try {
      const data = await fetchJSON(
        `${API}/documents/${selected.id}/corrections`,
        {
          method: "PATCH",
          headers: {
            "Content-Type": "application/json",
          },
          body: JSON.stringify({ corrections }),
        }
      );

      setSavedCorrections(data.corrections || {});
      setMessage("Corrections saved successfully.");
      setCorrections({});
      const refreshed = await fetchJSON(`${API}/documents/${selected.id}/result`);
      setResult(refreshed);
      setSavedCorrections(refreshed.corrections || data.corrections || {});
    } catch (error) {
      setMessage(error.message);
    } finally {
      setLoading(false);
    }
  };

  const extracted = result?.extracted_data;

  return (
    <div className="app">
      <aside className="sidebar">
        <div className="logo">
          <span className="logo-icon">D</span>
          <span>DocuMind</span>
        </div>

        <p className="nav-label">WORKSPACE</p>

        <button
          className={activeTab === "documents" ? "nav active" : "nav"}
          onClick={() => setActiveTab("documents")}
        >
          ▤ Documents
        </button>

        <button
          className={activeTab === "search" ? "nav active" : "nav"}
          onClick={() => setActiveTab("search")}
        >
          ⌕ Document Search
        </button>

        <button
          className={activeTab === "semantic" ? "nav active" : "nav"}
          onClick={() => setActiveTab("semantic")}
        >
          ✧ Semantic Search
        </button>

        <div className="sidebar-bottom">
          <span className="online-dot" />
          Backend connection configured
        </div>
      </aside>

      <main className="main">
        <header className="topbar">
          <div>
            <h1>Document Intelligence</h1>
            <p>Upload, process and manage your documents.</p>
          </div>

          <button
            className="primary-btn"
            onClick={() => fileInput.current?.click()}
            disabled={loading}
          >
            + Upload Documents
          </button>

          <input
            ref={fileInput}
            type="file"
            multiple
            accept=".pdf,.jpg,.jpeg,.png,.tif,.tiff"
            hidden
            onChange={(event) => {
              uploadFiles(Array.from(event.target.files || []));
              event.target.value = "";
            }}
          />
        </header>

        {message && (
          <div className="notice">
            {message}
            <button onClick={() => setMessage("")}>×</button>
          </div>
        )}

        <section className="stats">
          <div className="stat-card">
            <span>Total Documents</span>
            <strong>{documents.length}</strong>
          </div>

          <div className="stat-card">
            <span>Processing</span>
            <strong>
              {documents.filter((d) =>
                ["queued", "processing"].includes(d.status)
              ).length}
            </strong>
          </div>

          <div className="stat-card">
            <span>Completed</span>
            <strong>
              {documents.filter((d) => d.status === "completed").length}
            </strong>
          </div>

          <div className="stat-card">
            <span>Failed</span>
            <strong>
              {documents.filter((d) => d.status === "failed").length}
            </strong>
          </div>
        </section>

        {activeTab === "documents" && (
          <>
            <section className="content-card">
              <div className="section-heading">
                <div>
                  <h2>Documents</h2>
                  <p>Previously uploaded documents</p>
                </div>

                <button
                  className="secondary-btn"
                  onClick={() => fileInput.current?.click()}
                >
                  Upload files
                </button>
              </div>

              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Document</th>
                      <th>Status</th>
                      <th>Actions</th>
                    </tr>
                  </thead>

                  <tbody>
                    {documents.map((doc) => (
                      <tr key={doc.id}>
                        <td>
                          <strong>{doc.filename}</strong>
                          <small>{doc.id}</small>
                        </td>

                        <td>
                          <span className={`status ${doc.status}`}>
                            {doc.status}
                          </span>
                        </td>

                        <td className="actions">
                          <button onClick={() => checkStatus(doc)}>
                            Refresh
                          </button>

                          <button onClick={() => openDocument(doc)}>
                            View
                          </button>
                        </td>
                      </tr>
                    ))}

                    {documents.length === 0 && (
                      <tr>
                        <td colSpan="3" className="empty">
                          No documents found.
                        </td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>
            </section>

            {selected && (
              <section className="content-card detail-card">
                <div className="section-heading">
                  <div>
                    <h2>{selected.filename}</h2>
                    <p>
                      Status: <strong>{selected.status}</strong>
                    </p>
                  </div>

                  <button
                    className="secondary-btn"
                    onClick={() => {
                      setSelected(null);
                      setResult(null);
                      setDetailError("");
                    }}
                  >
                    Close
                  </button>
                </div>

                {resultLoading && (
                  <p className="muted">Loading extracted document...</p>
                )}

                {detailError && (
                  <div className="notice">
                    <strong>
                      {selected.status === "failed"
                        ? "Processing Failed"
                        : "Document Information"}
                    </strong>
                    <p>{detailError}</p>
                  </div>
                )}

                {extracted && (
                  <>
                    <div className="detail-stats">
                      <div>
                        <span>Pages</span>
                        <strong>{extracted.total_pages}</strong>
                      </div>

                      <div>
                        <span>Characters</span>
                        <strong>{extracted.total_characters}</strong>
                      </div>
                    </div>

                    <h3>Extracted Information</h3>

                    {extracted.pages?.map((page) => (
                      <div className="page-box" key={page.page}>
                        <strong>
                          Page {page.page} · {page.extraction_method}
                        </strong>

                        <pre>{page.text || "No text extracted."}</pre>
                      </div>
                    ))}

                    <h3>Saved Corrections</h3>

                    {Object.keys(savedCorrections).length ? (
                      <div className="correction-box">
                        {Object.entries(savedCorrections).map(([key, value]) => (
                          <div className="correction-item" key={key}>
                            <span>
                              <strong>{key}:</strong> {String(value)}
                            </span>
                          </div>
                        ))}
                      </div>
                    ) : (
                      <p className="muted">No saved corrections for this document.</p>
                    )}

                    <h3>Manual Corrections</h3>

                    <div className="correction-box">
                      <label>Field name</label>

                      <input
                        id="correction-field"
                        placeholder="Example: invoice_number"
                      />

                      <label>Correct value</label>

                      <input
                        id="correction-value"
                        placeholder="Enter corrected value"
                      />

                      <button
                        className="primary-btn"
                        onClick={() => {
                          const field = document
                            .getElementById("correction-field")
                            .value.trim();

                          const value = document.getElementById(
                            "correction-value"
                          ).value;

                          if (!field) {
                            setMessage("Enter a field name.");
                            return;
                          }

                          setCorrections((prev) => ({
                            ...prev,
                            [field]: value,
                          }));

                          document.getElementById("correction-field").value = "";
                          document.getElementById("correction-value").value = "";
                        }}
                      >
                        Add correction
                      </button>

                      {Object.entries(corrections).map(([key, value]) => (
                        <div className="correction-item" key={key}>
                          <span>
                            {key}: {String(value)}
                          </span>

                          <button
                            onClick={() =>
                              setCorrections((prev) => {
                                const next = { ...prev };
                                delete next[key];
                                return next;
                              })
                            }
                          >
                            Remove
                          </button>
                        </div>
                      ))}

                      <button
                        className="primary-btn"
                        disabled={
                          !Object.keys(corrections).length || loading
                        }
                        onClick={saveCorrections}
                      >
                        Save corrections
                      </button>
                    </div>

                    <h3>Validation Errors</h3>

                    {result.validation_errors?.length ? (
                      result.validation_errors.map((error, index) => (
                        <div className="page-box" key={error.id || index}>
                          <strong>{error.field_name || "Validation error"}</strong>
                          <p>{error.message}</p>
                        </div>
                      ))
                    ) : (
                      <p className="muted">
                        No validation errors returned by the backend.
                      </p>
                    )}
                  </>
                )}
              </section>
            )}
          </>
        )}

        {activeTab === "search" && (
          <section className="content-card">
            <h2>Document Search</h2>
            <p>Search documents by filename or extracted text.</p>

            <form className="search-form" onSubmit={searchDocuments}>
              <input
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Search documents..."
              />

              <button className="primary-btn" disabled={loading}>
                {loading ? "Searching..." : "Search"}
              </button>
            </form>

            <SearchResults
              results={searchResults}
              onSelect={openDocument}
            />
          </section>
        )}

        {activeTab === "semantic" && (
          <section className="content-card">
            <h2>Semantic Search</h2>
            <p>Search documents based on meaning and context.</p>

            <form className="search-form" onSubmit={runSemanticSearch}>
              <input
                value={semanticQuery}
                onChange={(e) => setSemanticQuery(e.target.value)}
                placeholder="Describe what you are looking for..."
              />

              <button className="primary-btn" disabled={loading}>
                {loading ? "Searching..." : "Search"}
              </button>
            </form>

            <SearchResults
              results={semanticResults}
              onSelect={openDocument}
            />
          </section>
        )}
      </main>
    </div>
  );
}

function SearchResults({ results, onSelect }) {
  if (!results.length) {
    return <p className="empty">No search results to display.</p>;
  }

  return (
    <div className="search-results">
      {results.map((item) => {
        const id = item.document_id || item.id;

        return (
          <div className="result-item" key={id}>
            <div>
              <strong>{item.filename || id}</strong>

              <p>
                {item.status || "Document"}
                {item.similarity_score !== undefined &&
                  ` · Similarity: ${(item.similarity_score * 100).toFixed(1)}%`}
              </p>
            </div>

            <button
              onClick={() =>
                onSelect({
                  id,
                  filename: item.filename || id,
                  status: item.status || "completed",
                  error_message: item.error_message || null,
                })
              }
            >
              View
            </button>
          </div>
        );
      })}
    </div>
  );
}

export default App;
