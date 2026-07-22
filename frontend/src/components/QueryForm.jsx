import React, { useState } from 'react';

function QueryForm({ onSubmit, disabled }) {
  const [query, setQuery] = useState('');

  const handleSubmit = (e) => {
    e.preventDefault();
    if (query.trim()) {
      onSubmit(query);
      setQuery('');
    }
  };

  return (
    <form className="query-form" onSubmit={handleSubmit}>
      <div className="form-group">
        <label htmlFor="query">Ask about financial exposure:</label>
        <textarea
          id="query"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="e.g., Who is exposed to TSMC? | What would happen if ASML faced disruption?"
          disabled={disabled}
          rows="3"
        />
      </div>
      <button type="submit" disabled={disabled || !query.trim()}>
        {disabled ? 'Analyzing...' : 'Analyze Exposure'}
      </button>

      <div className="examples">
        <p><strong>Example queries:</strong></p>
        <ul>
          <li>Who has material exposure to TSMC?</li>
          <li>Which companies would be affected if ASML faced supply disruption?</li>
          <li>What is the exposure chain from semiconductor suppliers to end manufacturers?</li>
          <li>TSMC supply chain disruption backtest</li>
        </ul>
      </div>
    </form>
  );
}

export default QueryForm;
