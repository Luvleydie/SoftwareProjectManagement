# UML diagrams

| View | Diagram and editable source | Reading note |
|---|---|---|
| Components | [Component view](../../docs/diagramas/D03-componentes.png) · [PlantUML](../../docs/diagramas/D03-componentes.puml) | A5 design view. Read alongside the current runtime map. |
| Consultation | [Retrieval sequence](../../docs/diagramas/D07-secuencia-consulta-rag.png) · [PlantUML](../../docs/diagramas/D07-secuencia-consulta-rag.puml) | The pilot supports cited private documents. The full legal-publication lifecycle is a proposed extension. |
| Deployment | [Deployment view](../../docs/diagramas/D04-despliegue.png) · [PlantUML](../../docs/diagramas/D04-despliegue.puml) | Production design. The classroom installation uses one Windows host. |

Current execution path:

```mermaid
flowchart LR
    Browser["React browser"] --> API["FastAPI"]
    API --> DB["XAMPP MySQL / MariaDB"]
    API --> Gemini["Gemini API"]
```
