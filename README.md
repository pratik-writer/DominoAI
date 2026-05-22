# Domino AI

Domino AI helps track how financial problems and supply chain disruptions spread between companies.

If a bank fails or a factory shuts down, the impact can move through many connected businesses. Domino AI is built to find those hidden links early.

## What It Does

Domino AI combines two types of analysis:

1. Semantic analysis using a vector database to read news, filings, and reports.
2. Structural analysis using a knowledge graph to map real relationships between entities.

By combining both, the system can produce clearer risk reports with stronger reasoning.

## Why It Matters

Most AI tools can summarize headlines, but they often miss indirect exposure.

Domino AI is designed to answer questions like:

- Which companies are indirectly exposed to a failed bank?
- What downstream businesses are at risk after a supplier outage?
- How could one event create broader market pressure?

## How It Works

1. A user asks a risk question.
2. The system retrieves relevant text context from the vector database.
3. The system retrieves relationship paths from the knowledge graph.
4. Both contexts are combined and used to generate the final response.

## Example

Question: Who is indirectly exposed to a TSMC shutdown?

The system can combine recent reporting with graph paths such as:

TSMC -> Foxconn -> Apple

This allows the final output to explain both the current event and the structural chain of impact.