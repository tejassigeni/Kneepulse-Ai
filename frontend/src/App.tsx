import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { AppLayout } from './components/AppLayout'
import { PhysioLayout } from './components/physio/PhysioLayout'
import { AuthProvider, ProtectedRoute, useAuth } from './context/AuthContext'
import { usePatientDashboard } from './hooks/usePatientDashboard'
import { usePhysioDashboard } from './hooks/usePhysioDashboard'
import { LiveSessionPage } from './pages/LiveSessionPage'
import { MyPerformancePage } from './pages/MyPerformancePage'
import { PatientOverviewPage } from './pages/PatientOverviewPage'
import { PatientProfilePage } from './pages/PatientProfilePage'
import { PatientSessionsPage } from './pages/PatientSessionsPage'
import { PatientLoginPage } from './pages/auth/PatientLoginPage'
import { PhysioLoginPage } from './pages/auth/PhysioLoginPage'
import { PhysioCaseloadPage } from './pages/physio/PhysioCaseloadPage'
import { PhysioPatientWorkspacePage } from './pages/physio/PhysioPatientWorkspacePage'

function RootRedirect() {
  const { user, loading } = useAuth()
  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50 text-sm text-slate-600">
        Loading session…
      </div>
    )
  }
  if (user?.role === 'physiotherapist') return <Navigate to="/physio" replace />
  if (user) return <Navigate to="/patient" replace />
  return <Navigate to="/patient/login" replace />
}

function PatientPortalRoutes() {
  const { user, logout } = useAuth()
  const state = usePatientDashboard(user?.actor_id ?? null)

  return (
    <AppLayout
      patients={state.patients}
      selectedPatientId={state.selectedPatientId}
      onSelectPatient={state.setSelectedPatientId}
      signedInName={user?.display_name ?? null}
      onLogout={() => void logout()}
      onRefresh={() => void state.refreshAll()}
      loading={state.loading}
      error={state.error}
      actionMessage={state.actionMessage}
      onClearMessages={state.clearMessages}
    >
      <Routes>
        <Route index element={<PatientOverviewPage state={state} />} />
        <Route path="live" element={<LiveSessionPage state={state} />} />
        <Route path="performance" element={<MyPerformancePage state={state} />} />
        <Route path="sessions" element={<PatientSessionsPage state={state} />} />
        <Route path="profile" element={<PatientProfilePage state={state} />} />
        <Route path="*" element={<Navigate to="/patient" replace />} />
      </Routes>
    </AppLayout>
  )
}

function PhysioPortalRoutes() {
  const { user, logout } = useAuth()
  const state = usePhysioDashboard(user?.actor_id ?? null)

  return (
    <PhysioLayout
      physiotherapists={state.physiotherapists}
      selectedPhysioId={state.selectedPhysioId}
      onSelectPhysio={state.setSelectedPhysioId}
      signedInName={user?.display_name ?? null}
      onLogout={() => void logout()}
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
    <AuthProvider>
      <Routes>
        <Route path="/" element={<RootRedirect />} />
        <Route path="/patient/login" element={<PatientLoginPage />} />
        <Route path="/physiotherapist/login" element={<PhysioLoginPage />} />
        <Route
          path="/patient/*"
          element={
            <ProtectedRoute allowedRole="patient">
              <PatientPortalRoutes />
            </ProtectedRoute>
          }
        />
        <Route
          path="/physio/*"
          element={
            <ProtectedRoute allowedRole="physiotherapist">
              <PhysioPortalRoutes />
            </ProtectedRoute>
          }
        />
        <Route path="*" element={<RootRedirect />} />
      </Routes>
    </AuthProvider>
  )
}

export default function App() {
  return (
    <BrowserRouter>
      <AppRoutes />
    </BrowserRouter>
  )
}
