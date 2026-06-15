# The RAG Advisor

## What the Advisor Does

The PRISM advisor takes the live diagnosis results -- verdict, health index, ISO
zone, matched fault frequencies, severity level, and shaft speed -- and produces
a written recommendation that is specific to the current machine state. The advice
is grounded in retrieved knowledge documents and every claim is cited, so the
operator can trace where the recommendation came from rather than receiving an
opaque output.

The advisor answers two types of questions. The first is automatic: after every
diagnosis, the advisor retrieves relevant knowledge and generates a structured
recommendation covering what the diagnosis means, what actions to consider, and
what to monitor next. The second is interactive: the operator or engineer can type
a follow-up question about the current diagnosis and receive a direct, cited answer.

## What RAG Is

RAG stands for Retrieval-Augmented Generation. It is an approach to language model
use that combines a retrieval step with a generation step, rather than relying on
the language model's training knowledge alone.

In a standard language model query the model draws on patterns learned during
training. If the question requires specific knowledge about a particular machine,
a specific bearing type, or the current state of a specific system, the training
knowledge may be outdated, generic, or simply absent.

RAG addresses this by first retrieving relevant passages from a curated knowledge
base that is specific to the domain and the machine, and then providing those
passages to the language model as context for generating the answer. The model
synthesizes an answer grounded in the retrieved documents rather than in generic
training knowledge. This makes the output more accurate, more specific, and
auditable through citations.

## The Knowledge Base

The knowledge base is a collection of structured documents covering bearing
fundamentals, fault types and frequencies, signal processing methods, ISO severity
standards, the ZHT1 rig, maintenance practices, and the PRISM system itself. Each
document is focused on a single topic so that retrieval can match a query to the
most relevant content without pulling in unrelated material.

The documents are split into chunks of manageable size before indexing. Keeping
each source document to a single topic makes the chunks coherent: a chunk about
envelope analysis contains only envelope analysis content, so when it is retrieved
for a bearing fault query it contributes focused, relevant context rather than a
mixture of topics.

## Vector Embeddings and Similarity Search

Each chunk of text is converted into a numerical vector called an embedding using
a sentence embedding model. The embedding model used in PRISM is MiniLM, a compact
but effective model that runs locally using ONNX, with no external API call
required. MiniLM maps each text chunk to a point in a high-dimensional vector
space such that chunks with similar meaning are close together.

When a query arrives, the query text is embedded using the same model to produce a
query vector. The retrieval step finds the chunks whose vectors are closest to the
query vector, measured by cosine similarity. These are the chunks most semantically
relevant to the query, not merely those that share exact keywords.

## ChromaDB as the Vector Store

The chunk embeddings are stored in ChromaDB, an open-source vector database
designed for embedding-based retrieval. ChromaDB stores both the embedding vectors
and the original text of each chunk, along with metadata such as the source
document name. When retrieval is performed, ChromaDB returns the top-k most similar
chunks along with their source metadata, which is what the advisor uses to generate
citations.

The knowledge base is built once by running the ingestion script, which reads the
source documents, splits them into chunks, embeds each chunk with MiniLM, and
stores the results in ChromaDB. After ingestion the vector store persists on disk
and is loaded at startup. Adding new knowledge documents requires re-running the
ingestion script.

## Grounding and Citations

Grounding means that every factual claim in the advisor output is supported by a
retrieved chunk, and the source of that chunk is cited. The advisor is explicitly
instructed not to introduce claims that are not supported by the retrieved context.
This prevents the language model from generating plausible-sounding but incorrect
statements, a failure mode known as hallucination.

Citations appear as references to the source document for each piece of advice.
An engineer reading the advice can identify exactly which part of the knowledge
base the recommendation came from and assess its applicability.

## The Generation Step

After retrieval, the top-k chunks and the live diagnosis numbers are assembled into
a prompt that is sent to a language model for generation. The prompt instructs the
model to answer using only the provided context, to cite its sources, and to tailor
the response to the specific diagnosis values rather than producing generic advice.

PRISM supports several language model backends for the generation step. The default
in deployment is Groq with the Llama 3 family, which provides fast inference via
API. An Anthropic backend is also supported. If no API key is available or the
network call fails, the advisor falls back to a template-based response that
formats the retrieved chunks into structured advice without a generative model.
The fallback ensures the advisor always produces output even in offline or
API-failure conditions.

## How the Advisor Uses the Live Diagnosis

The advisor receives the full Diagnosis object from the physics and model pipeline
and uses its fields to construct a machine-specific query. The query includes the
verdict, the matched fault families, the ISO zone, the health index, and the shaft
speed. This specificity is what makes the retrieval relevant: a query that includes
the confirmed fault type and severity pulls different chunks than a generic bearing
query, and the generated advice is correspondingly specific.

For an outer-race fault at high severity, the retrieval will surface content about
BPFO signatures, outer-race failure progression, recommended inspection actions,
and urgency guidance based on the ISO zone. For a healthy bearing in zone C, the
retrieval will surface content about elevated overall vibration without a confirmed
bearing fault, and the advice will address the possible shaft or structural causes.
