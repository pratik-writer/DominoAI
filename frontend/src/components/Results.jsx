import React from 'react';

function Results({ data }) {
  return (
    <div className="results">
      {data.answer && (
        <div className="answer-section">
          <h2>Analysis</h2>
          <p className="answer-text">{data.answer}</p>
        </div>
      )}

      {data.sources && data.sources.length > 0 && (
        <div className="sources-section">
          <h3>Supporting Evidence ({data.sources.length} articles)</h3>
          <div className="sources-list">
            {data.sources.map((source, idx) => (
              <div key={idx} className="source-item">
                <div className="source-header">
                  <strong>{source.title || source.id}</strong>
                  <span className="source-id">{source.id}</span>
                </div>
                {source.excerpt && (
                  <p className="source-excerpt">{source.excerpt}</p>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      {data.exposed_entities && data.exposed_entities.length > 0 && (
        <div className="entities-section">
          <h3>Exposed Entities Identified ({data.exposed_entities.length})</h3>
          <div className="entities-grid">
            {data.exposed_entities.map((entity, idx) => (
              <div key={idx} className="entity-card">
                <div className="entity-name">{entity}</div>
              </div>
            ))}
          </div>
        </div>
      )}

      {!data.answer && !data.sources && !data.exposed_entities && (
        <div className="empty-result">
          <p>No results found. Try refining your query.</p>
        </div>
      )}
    </div>
  );
}

export default Results;
