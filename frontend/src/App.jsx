import { Navigate, Route, Routes } from "react-router-dom";
import { useAuth } from "./context/AuthContext.jsx";
import { homePathForRole, ROLES } from "./auth/roles.js";
import ProtectedRoute from "./components/ProtectedRoute.jsx";
import AppShell from "./components/AppShell.jsx";
import Spinner from "./components/Spinner.jsx";
import LoginPage from "./pages/auth/LoginPage.jsx";
import RegisterPage from "./pages/auth/RegisterPage.jsx";
import AdminDashboard from "./pages/admin/AdminDashboard.jsx";
import StudentDashboard from "./pages/student/StudentDashboard.jsx";
import CompanyDashboard from "./pages/company/CompanyDashboard.jsx";
import CompanyDrivesPage from "./pages/company/DrivesPage.jsx";
import PostDrivePage from "./pages/company/PostDrivePage.jsx";
import StudentDrivesPage from "./pages/student/DrivesPage.jsx";
import StudentApplicationsPage from "./pages/student/ApplicationsPage.jsx";
import ApplicantsPage from "./pages/company/ApplicantsPage.jsx";
import StudentInterviewsPage from "./pages/student/InterviewsPage.jsx";
import InterviewSlotsPage from "./pages/company/InterviewSlotsPage.jsx";
import StudentAssessmentsPage from "./pages/student/AssessmentsPage.jsx";
import TakeAssessmentPage from "./pages/student/TakeAssessmentPage.jsx";
import CompanyAssessmentPage from "./pages/company/AssessmentPage.jsx";
import DriveAnalyticsPage from "./pages/company/DriveAnalyticsPage.jsx";
import StudentProfilePage from "./pages/student/ProfilePage.jsx";
import NotFoundPage from "./pages/NotFoundPage.jsx";

function HomeRedirect() {
  const { user, loading } = useAuth();
  if (loading) return <Spinner label="Loading..." />;
  return <Navigate to={user ? homePathForRole(user.role) : "/login"} replace />;
}

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<HomeRedirect />} />
      <Route path="/login" element={<LoginPage />} />
      <Route path="/register" element={<RegisterPage />} />

      <Route
        path="/admin"
        element={
          <ProtectedRoute allowedRoles={[ROLES.ADMIN]}>
            <AppShell><AdminDashboard /></AppShell>
          </ProtectedRoute>
        }
      />
      <Route
        path="/student"
        element={
          <ProtectedRoute allowedRoles={[ROLES.STUDENT]}>
            <AppShell><StudentDashboard /></AppShell>
          </ProtectedRoute>
        }
      />
      <Route
        path="/company"
        element={
          <ProtectedRoute allowedRoles={[ROLES.COMPANY]}>
            <AppShell><CompanyDashboard /></AppShell>
          </ProtectedRoute>
        }
      />
      <Route
        path="/student/drives"
        element={
          <ProtectedRoute allowedRoles={[ROLES.STUDENT]}>
            <AppShell><StudentDrivesPage /></AppShell>
          </ProtectedRoute>
        }
      />
      <Route
        path="/student/applications"
        element={
          <ProtectedRoute allowedRoles={[ROLES.STUDENT]}>
            <AppShell><StudentApplicationsPage /></AppShell>
          </ProtectedRoute>
        }
      />
      <Route
        path="/student/interviews"
        element={
          <ProtectedRoute allowedRoles={[ROLES.STUDENT]}>
            <AppShell><StudentInterviewsPage /></AppShell>
          </ProtectedRoute>
        }
      />
      <Route
        path="/student/assessments"
        element={
          <ProtectedRoute allowedRoles={[ROLES.STUDENT]}>
            <AppShell><StudentAssessmentsPage /></AppShell>
          </ProtectedRoute>
        }
      />
      <Route
        path="/student/assessments/:assessmentId"
        element={
          <ProtectedRoute allowedRoles={[ROLES.STUDENT]}>
            <AppShell><TakeAssessmentPage /></AppShell>
          </ProtectedRoute>
        }
      />
      <Route
        path="/student/profile"
        element={
          <ProtectedRoute allowedRoles={[ROLES.STUDENT]}>
            <AppShell><StudentProfilePage /></AppShell>
          </ProtectedRoute>
        }
      />
      <Route
        path="/company/drives"
        element={
          <ProtectedRoute allowedRoles={[ROLES.COMPANY]}>
            <AppShell><CompanyDrivesPage /></AppShell>
          </ProtectedRoute>
        }
      />
      <Route
        path="/company/drives/new"
        element={
          <ProtectedRoute allowedRoles={[ROLES.COMPANY]}>
            <AppShell><PostDrivePage /></AppShell>
          </ProtectedRoute>
        }
      />

      <Route
        path="/company/drives/:driveId/applicants"
        element={
          <ProtectedRoute allowedRoles={[ROLES.COMPANY]}>
            <AppShell><ApplicantsPage /></AppShell>
          </ProtectedRoute>
        }
      />

      <Route
        path="/company/drives/:driveId/interviews"
        element={
          <ProtectedRoute allowedRoles={[ROLES.COMPANY]}>
            <AppShell><InterviewSlotsPage /></AppShell>
          </ProtectedRoute>
        }
      />

      <Route
        path="/company/drives/:driveId/assessment"
        element={
          <ProtectedRoute allowedRoles={[ROLES.COMPANY]}>
            <AppShell><CompanyAssessmentPage /></AppShell>
          </ProtectedRoute>
        }
      />

      <Route
        path="/company/drives/:driveId/analytics"
        element={
          <ProtectedRoute allowedRoles={[ROLES.COMPANY]}>
            <AppShell><DriveAnalyticsPage /></AppShell>
          </ProtectedRoute>
        }
      />

      <Route path="*" element={<NotFoundPage />} />
    </Routes>
  );
}
