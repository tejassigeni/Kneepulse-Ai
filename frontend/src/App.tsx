import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { AppLayout } from './components/AppLayout'
import { PhysioLayout } from './components/physio/PhysioLayout'
import { usePatientDashboard } from './hooks/usePatientDashboard'
import { usePhysioDashboard } from './hooks/usePhysioDashboard'
import { PatientOverviewPage } from './pages/PatientOverviewPage'
import { PatientProfilePage } from './pages/PatientProfilePage'
import { PatientSessionsPage } from './pages/PatientSessionsPage'
import { PhysioCaseloadPage } from './pages/physio/PhysioCaseloadPage'
import { PhysioPatientWorkspacePage } from './pages/physio/PhysioPatientWorkspacePage'

function PatientPortalRoutes() {
  const state = usePatientDashboard()

  return (
    <AppLayout
      patients={state.patients}
      selectedPatientId={state.selectedPatientId}
      onSelectPatient={state.setSelectedPatientId}
      onRefresh={() => void state.refreshAll()}
      loading={state.loading}
      error={state.error}
      actionMessage={state.actionMessage}
      onClearMessages={state.clearMessages}
    >
      <Routes>
        <Route index element={<PatientOverviewPage state={state} />} />
        <Route path="sessions" element={<PatientSessionsPage state={state} />} />
        <Route path="profile" element={<PatientProfilePage state={state} />} />
        <Route path="*" element={<Navigate to="/patient" replace />} />
      </Routes>
    </AppLayout>
  )
}

function PhysioPortalRoutes() {
  const state = usePhysioDashboard()

  return (
    <PhysioLayout
      physiotherapists={state.physiotherapists}
      selectedPhysioId={state.selectedPhysioId}
      onSelectPhysio={state.setSelectedPhysioId}
      tokenIssued={state.tokenIssued}
      onRefresh={() => void state.refreshAll()}
      loading={state.loading}
      error={state.error}
      actionMessage={state.actionMessage}
      onClearMessages={state.clearMessages}
    >
      <Routes>
        <Route index element={<PhysioCaseloadPage state={state} />} />
        <Route path="patient" element={<PhysioPatientWorkspacePage state={state} />} />
        <Route path="*" element={<Navigate to="/physio" replace />} />
      </Routes>
    </PhysioLayout>
  )
}

export function AppRoutes() {
  return (
    <Routes>
      <Route path="/" element={<Navigate to="/patient" replace />} />
      <Route path="/patient/*" element={<PatientPortalRoutes />} />
      <Route path="/physio/*" element={<PhysioPortalRoutes />} />
      <Route path="*" element={<Navigate to="/patient" replace />} />
    </Routes>
  )
}

export default function App() {
  return (
    <BrowserRouter>
      <AppRoutes />
    </BrowserRouter>
  )
}
