# AI integration

For a photo, the user grants consent and sends a supported image to the backend. The server removes EXIF metadata and requests structured fields from the cloud model. The application compares the read fields with the reference and records discrepancies, missing information and expiry. A user can inspect the reading or correct it with a reason.

For a document question, the user selects case documents and authorizes semantic indexing as applicable. The backend splits text into passages, stores embeddings and retrieves relevant passages within the user's workspace. It checks the model's private citations against the passages supplied. A bad citation or provider failure must be visible. The three procedure guides also have their own limited source catalog.

The verified classroom provider is Gemini Flash Lite, using 768-dimensional vectors. OpenAI is an alternative server setting requiring its own funded key. Pass access through a private, owner-controlled channel. Use the three synthetic photos and the citation check when changing providers or embedding models. [Provider adapters](../../backend/app/ai.py) · [Vector search](../../backend/app/vector_search.py) · [Photo review](../../backend/app/document_review.py) · [Verification results](../../Documentation/VERIFICACION-IMPLEMENTACION.md)
