import React, { useState } from 'react';
import './App.css';
import QueryForm from './components/QueryForm';
import Results from './components/Results';

function App() {
  const [results, setResults] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  const handleQuery = async (query) => {
    setLoading(true);
    setError(null);
    setResults(null);

    try {
      const apiUrl = process.env.REACT_APP_API_URL || 'http://localhost:8000';
      const response = await fetch(`${apiUrl}/ask`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({ query }),
      });

      if (!response.ok) {
        throw new Error(`API error: ${response.statusText}`);
      }

      const data = await response.json();
      setResults(data);
    } catch (err) {
      setError(err.message || 'Failed to query API');
      console.error('Query error:', err);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="app">
      <header className="header">
        <h1>Domino AI</h1>
        <p>Financial Contagion Analysis Through Supply Chain Networks</p>
      </header>

      <main className="container">
        <QueryForm onSubmit={handleQuery} disabled={loading} />

        {loading && (
          <div className="loading">
            <p>Analyzing financial exposure...</p>
          </div>
        )}

        {error && (
          <div className="error">
            <p>Error: {error}</p>
          </div>
        )}

        {results && <Results data={results} />}
      </main>

      <footer className="footer">
        <p>Powered by hybrid RAG with knowledge graphs from SEC EDGAR filings</p>
      </footer>
    </div>
  );
}

export default App;
