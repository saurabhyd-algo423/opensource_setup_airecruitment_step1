import { BrowserRouter, Routes, Route } from "react-router-dom";
import Login from "./pages/Login";
import Dashboard from "./pages/Dashboard";
import Resumes from "./components/Resumes/resumes";
import Jd from "./components/JDs/jd";
import SelectedResumes from "./components/Selectedresumes/Selectedresumes";
import AddInterviewLink from "./components/AddInterviewLink/AddInterviewLink";
import ScheduledInterviews from "./components/ScheduledInterviews/ScheduledInterviews";
import Evaluation from "./components/Evaluation/Evaluation";
import ProtectedRoute from "./ProtectedRoute";

import "react-toastify/dist/ReactToastify.css";
import { ToastContainer } from "react-toastify";
import StatusDashboard from "./components/StatusDashboard/StatusDashboard";
import JdStatus from "./components/StatusDashboard/JdStatus";
import UserManagement from "./pages/UserManagement";
import CostDashboard from "./pages/CostDashboard";
import LiveCost from "./pages/LiveCost";
import InterviewCost from "./pages/InterviewCost";

function App() {
  return (
    <>
      <BrowserRouter>
        <Routes>
          <Route path="/" element={<Login />} />

          <Route
            path="/dashboard"
            element={
              <ProtectedRoute>
                <Dashboard />
              </ProtectedRoute>
            }
          />

          <Route
            path="/users"
            element={
              <ProtectedRoute allowedRoles={["admin"]}>
                <UserManagement />
              </ProtectedRoute>
            }
          />

          <Route
            path="/cost-dashboard"
            element={
              <ProtectedRoute allowedRoles={["admin"]}>
                <CostDashboard />
              </ProtectedRoute>
            }
          />

          <Route
            path="/live-cost"
            element={
              <ProtectedRoute allowedRoles={["admin"]}>
                <LiveCost />
              </ProtectedRoute>
            }
          />

          <Route
            path="/interview-cost"
            element={
              <ProtectedRoute allowedRoles={["admin"]}>
                <InterviewCost />
              </ProtectedRoute>
            }
          />

          <Route
            path="/resumes"
            element={
              <ProtectedRoute>
                <Resumes />
              </ProtectedRoute>
            }
          />

          <Route
            path="/jds"
            element={
              <ProtectedRoute>
                <Jd />
              </ProtectedRoute>
            }
          />

          <Route
            path="/selected-resumes/:jdId"
            element={
              <ProtectedRoute>
                <SelectedResumes />
              </ProtectedRoute>
            }
          />

          <Route
            path="/status/:id"
            element={
              <ProtectedRoute>
                <StatusDashboard />
              </ProtectedRoute>
            }
          />

          <Route
            path="/addinterviewlink/:jdId"
            element={
              <ProtectedRoute>
                <AddInterviewLink />
              </ProtectedRoute>
            }
          />

          <Route
            path="/scheduled-interviews"
            element={
              <ProtectedRoute>
                <ScheduledInterviews />
              </ProtectedRoute>
            }
          />

          <Route
            path="/evaluation"
            element={
              <ProtectedRoute>
                <Evaluation />
              </ProtectedRoute>
            }
          />
          
             <Route
            path="/status-dashboard"
            element={
              <ProtectedRoute>
                <JdStatus />
              </ProtectedRoute>
            }
          />
        </Routes>
     


      </BrowserRouter>

      <ToastContainer position="bottom-right" autoClose={3000} />
      <ToastContainer
        containerId="duplicate-notifications"
        position="top-center"
        autoClose={5000}
        hideProgressBar
        closeButton={false}
        toastClassName="duplicate-notice-toast"
      />
    </>
  );
}

export default App;