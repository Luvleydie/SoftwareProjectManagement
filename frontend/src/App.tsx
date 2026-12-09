import { Activity, useRef, useState } from "react";
import {
  Scale,
  MessagesSquare,
  FolderOpen,
  Files,
  FilePenLine,
  LibraryBig,
  Settings2,
  Plus,
  ShieldCheck,
  X,
  ClipboardList,
  UserRound,
  History,
  Menu,
} from "lucide-react";
import { API_MODE, api } from "./api";
import { useWorkspace } from "./useWorkspace";
import CaseForm from "./CaseForm";
import ConsultationView from "./ConsultationView";
import AuthView from "./AuthView";
import {
  CasesView,
  DocumentsView,
  DraftsView,
  SettingsView,
} from "./WorkspaceViews";
import { Modal } from "./components";
import ServiceStatus from "./ServiceStatus";
import SaulBrand from "./SaulBrand";
import ProceduresView from "./ProceduresView";
import { ProfileView, MexicoSourcesView } from "./AccountWorkflows";
import HistoryView from "./HistoryView";
import type { HistoryTarget } from "./types";

const navigation = [
  { id: "tramites", label: "Trámites", icon: ClipboardList },
  { id: "consultas", label: "Chat", icon: MessagesSquare },
  { id: "expedientes", label: "Expedientes", icon: FolderOpen },
  { id: "documentos", label: "Documentos", icon: Files },
  { id: "borradores", label: "Borradores", icon: FilePenLine },
  { id: "fuentes", label: "Fuentes jurídicas", icon: LibraryBig },
  { id: "perfil", label: "Mi perfil", icon: UserRound },
  { id: "historial", label: "Historial", icon: History },
] as const;

export default function App() {
  const w = useWorkspace();
  const [showPracticeProfiles, setShowPracticeProfiles] = useState(false);
  const menuButton = useRef<HTMLButtonElement>(null);
  const pageTitle = useRef<HTMLHeadingElement>(null);
  const {
    view,
    data,
    navigate,
  } = w;
  function openSection(next: typeof view) {
    const moveFocus = w.mobileMenu;
    navigate(next);
    if (moveFocus) requestAnimationFrame(() => pageTitle.current?.focus());
  }
  function openCaseFiles(caseId: string) {
    w.setCaseFilter(caseId);
    navigate("documentos");
  }
  function openHistoryTarget(target: HistoryTarget) {
    switch (target.type) {
      case "conversation": w.openChat("", "", false, target.id); break;
      case "document": {
        const document = data.documents.find(item => item.id === target.id);
        if (document) {
          w.setCaseFilter(document.case_id);
          navigate("documentos", target);
        }
        break;
      }
      case "draft": navigate("borradores", target); break;
      case "tasks": navigate("expedientes", target); break;
      case "profile": navigate("perfil"); break;
      case "case": {
        const record = data.cases.find(item => item.id === target.id);
        if (record) {
          navigate("expedientes");
          w.setCaseForm(record);
        }
        break;
      }
    }
  }
  const initials = w.user?.name.trim().split(/\s+/).slice(0, 2).map((part) => part[0]).join("").toUpperCase() || "BC";
  if (w.loading)
    return (
      <div className="loading-screen">
        <SaulBrand />
        <p>Preparando tu espacio…</p>
      </div>
    );
  if (API_MODE && !w.user)
    return <AuthView startWithProfiles={showPracticeProfiles} onAuthenticated={u => { setShowPracticeProfiles(false); void w.authenticated(u); }} health={w.health} healthError={w.healthError} healthLoading={w.healthLoading} onRefreshHealth={w.refreshHealth} />;
  if (w.loadError)
    return (
      <div className="loading-screen">
        <h1>No se pudo abrir tu espacio</h1>
        <p role="alert">{w.loadError}</p>
        <button
          className="button primary"
          onClick={() => w.user && void w.authenticated(w.user)}
        >
          Reintentar
        </button>
      </div>
    );
  return (
    <div className="app-shell">
      <a href="#main-content" className="skip-link" onClick={event => { event.preventDefault(); pageTitle.current?.focus(); }}>
        Saltar al contenido
      </a>
      <aside className="sidebar" data-menu-open={w.mobileMenu} onKeyDown={event => {
        if (event.key === "Escape" && w.mobileMenu) { w.setMobileMenu(false); menuButton.current?.focus(); }
      }}>
        <a className="brand" href="#inicio" onClick={() => openSection("inicio")}>
          <SaulBrand />
        </a>
        <button ref={menuButton} type="button" className="menu-toggle" aria-expanded={w.mobileMenu} aria-controls="workspace-navigation workspace-account" onClick={() => w.setMobileMenu(!w.mobileMenu)}>
          {w.mobileMenu ? <X size={18} /> : <Menu size={18} />} Menú
        </button>
        <nav id="workspace-navigation" aria-label="Navegación principal">
          {navigation.map(({ id, label, icon: Icon }) => (
            <button
              key={id}
              aria-label={label}
              onClick={() => openSection(id)}
              className={`nav-item ${(view === id || (id === "consultas" && view === "inicio")) ? "active" : ""}`}
              aria-current={(view === id || (id === "consultas" && view === "inicio")) ? "page" : undefined}
            >
              <Icon size={19} />
              {label}
              {id === "expedientes" && data.cases.length > 0 && (
                <span className="nav-count">{data.cases.length}</span>
              )}
            </button>
          ))}
        </nav>
        <div id="workspace-account" className="sidebar-bottom">
          <button
            className={`nav-item ${view === "ajustes" ? "active" : ""}`}
            onClick={() => openSection("ajustes")}
          >
            <Settings2 size={19} /> Configuración
          </button>
          <div className="profile">
            <span className="avatar">{initials}</span>
            <div>
              <strong>
                {API_MODE ? w.user?.name : "Espacio de demostración"}
              </strong>
              {w.user?.demo_profile
                ? <button className="practice-change" type="button" onClick={() => { setShowPracticeProfiles(true); void w.logout(); }}>Cambiar de perfil</button>
                : <span>{API_MODE ? "Mi cuenta" : "Versión inicial"}</span>}
            </div>
          </div>
        </div>
      </aside>
      <div className="main-shell">
        <main id="main-content">
          <div className="page-heading">
            <div>
              <h1 ref={pageTitle} tabIndex={-1}>
                {view === "inicio"
                  ? "Chat"
                  : (navigation.find((n) => n.id === view)?.label ??
                    "Configuración")}
              </h1>
            </div>
            {view === "expedientes" && <button className="button primary" onClick={w.createCase}>
              <Plus size={17} /> Nuevo expediente
            </button>}
          </div>
          {API_MODE && view !== "ajustes" && (w.healthError || (w.health && !w.health.database.connected)) && (
            <ServiceStatus health={w.health} error={w.healthError} loading={w.healthLoading} onRefresh={w.refreshHealth} />
          )}
          {view === "expedientes" && (
            <CasesView
              data={data}
              initialTasksCaseId={w.historyTarget?.type === "tasks" ? w.historyTarget.id : undefined}
              search={w.search}
              setSearch={w.setSearch}
              onCreate={w.createCase}
              onEdit={w.setCaseForm}
              onAsk={w.askAbout}
              onOpenFiles={openCaseFiles}
              onOpenExample={async slug => {
                const result = await api.openProcedureExample(slug);
                await w.refreshWorkspace();
                openCaseFiles(result.case_id);
              }}
            />
          )}
          {view === "tramites" && <ProceduresView
            data={data} health={w.health} practiceProfile={!!w.user?.demo_profile}
            initialCaseId={w.historyTarget?.type === "case" ? w.historyTarget.id : undefined}
            onSaveCase={w.saveCase} onRefresh={w.refreshWorkspace} notify={w.notify}
            onProfile={() => navigate("perfil")} onStartDraft={caseId => navigate("borradores", { type: "case", id: caseId })}
            onGuide={async procedure => {
              const question = `Para el trámite «${procedure.title}», ¿qué necesito, qué es opcional y cuál es el siguiente paso?`;
              const answer = await w.submitQuery(question, "", [], "ai", undefined, true, "guia-" + procedure.id);
              if (window.location.hash === "#tramites") w.openChat("", "", false, answer.conversation_id || answer.id);
            }}
          />}
          {view === "perfil" && <ProfileView onRefresh={w.refreshWorkspace} />}
          {view === "historial" && <HistoryView data={data} onOpen={openHistoryTarget} onRefreshWorkspace={w.refreshWorkspace} />}
          {view === "documentos" && (
            <DocumentsView
              data={data}
              initialDocumentId={w.historyTarget?.type === "document" ? w.historyTarget.id : undefined}
              onChatExamples={() => w.openChat("", "", true)}
              onProcedures={caseId => navigate("tramites", caseId ? { type: "case", id: caseId } : null)}
              onCreateCase={w.createCase}
              onImported={w.rememberDocument}
              onSave={w.saveDocument}
              onDelete={w.deleteDocument}
              notify={w.notify}
              caseFilter={w.caseFilter}
              setCaseFilter={w.setCaseFilter}
              onRefresh={w.refreshWorkspace}
              health={w.health}
            />
          )}
          {view === "borradores" && (
            <DraftsView
              data={data}
              initialDraftId={w.historyTarget?.type === "draft" ? w.historyTarget.id : undefined}
              initialCaseId={w.historyTarget?.type === "case" ? w.historyTarget.id : undefined}
              onCreateCase={w.createCase}
              onSave={w.saveDraft}
              onGenerate={w.generateDraft}
              onFileVersion={w.fileDraftVersion}
              onOpenDocument={doc => { w.setCaseFilter(doc.case_id); navigate("documentos", { type: "document", id: doc.id }); }}
              onDelete={w.deleteDraft}
              notify={w.notify}
              onHistory={w.getDraftVersions}
              health={w.health}
            />
          )}
          <Activity mode={view === "consultas" || view === "inicio" ? "visible" : "hidden"}>
            <ConsultationView
              key={w.chatStart.key}
              data={data}
              startWithFiles={w.chatStart.files}
              selectedCase={w.chatStart.caseId}
              initialQuestion={w.chatStart.question}
              initialThreadId={w.chatStart.threadId}
              practiceProfile={!!w.user?.demo_profile}
              onSubmit={w.submitQuery}
              onUpload={async (file, caseId) => { const saved = await api.uploadDocument(file, caseId); await w.refreshWorkspace(); return saved; }}
              onCreateCase={w.createCase}
              notify={w.notify}
              health={w.health}
            />
          </Activity>
          {view === "fuentes" && <MexicoSourcesView />}
          {view === "ajustes" && (
            <SettingsView
              onExport={w.exportWorkspace}
              demo={!API_MODE}
              onReset={w.reset}
              onLogout={w.logout}
              health={w.health}
              healthError={w.healthError}
              healthLoading={w.healthLoading}
              onRefreshHealth={w.refreshHealth}
            />
          )}
          <footer className="page-footer">
            <span>
              <Scale size={14} /> Better Call Saul · Proyecto académico
            </span>
            <span>Orientación en México · Requiere revisión profesional.</span>
          </footer>
        </main>
      </div>
      {w.caseForm && (
        <CaseForm
          initial={w.caseForm}
          onSave={w.saveCase}
          onClose={() => w.setCaseForm(null)}
          onDelete={
            data.cases.some((c) => c.id === w.caseForm!.id)
              ? () => w.deleteCase(w.caseForm!)
              : undefined
          }
        />
      )}
      {w.confirm && (
        <Modal
          title={w.confirm.title}
          onClose={() => {
            if (!w.confirmBusy) w.setConfirm(null);
          }}
        >
          <p className="confirm-description">{w.confirm.description}</p>
          <div className="modal-actions">
            <button
              className="button secondary"
              disabled={w.confirmBusy}
              onClick={() => w.setConfirm(null)}
            >
              Cancelar
            </button>
            <button
              className="button destructive"
              disabled={w.confirmBusy}
              onClick={async () => {
                w.setConfirmBusy(true);
                try {
                  await w.confirm!.action();
                  w.setConfirm(null);
                } catch (e) {
                  w.notify((e as Error).message);
                } finally {
                  w.setConfirmBusy(false);
                }
              }}
            >
              {w.confirmBusy ? "Eliminando…" : "Confirmar eliminación"}
            </button>
          </div>
        </Modal>
      )}
      {w.toast && (
        <div className="toast" role="status">
          <ShieldCheck size={18} />
          <span>{w.toast}</span>
          <button
            className="icon-button"
            aria-label="Cerrar aviso"
            onClick={() => w.setToast("")}
          >
            <X size={16} />
          </button>
        </div>
      )}
    </div>
  );
}
