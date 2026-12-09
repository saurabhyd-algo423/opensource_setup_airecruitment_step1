// Helper utility to download candidate resumes, screening reports, interview reports, and JD files
import { toast } from "react-toastify";

const API_BASE =
  import.meta.env.VITE_API_BASE_URL ||
  "https://algo-recruitment-backend.niceflower-8d4e931c.eastus.azurecontainerapps.io";

export const getApiBaseUrl = (): string => API_BASE;

export const formatDownloadFilename = (
  name: string,
  docType: "Resume" | "Screening_Report" | "Interview_Report" | "JD",
  ext: string = ".pdf"
): string => {
  const cleanName = (name || "Document")
    .trim()
    .replace(/[\s_]+/g, "_")
    .replace(/[^\w\-]/g, "_")
    .replace(/^_+|_+$/g, "") || "Document";
  const cleanExt = ext.startsWith(".") ? ext : `.${ext}`;
  return `${cleanName}_${docType}${cleanExt}`;
};

export const downloadDocument = async (
  endpointOrUrl: string,
  fallbackFilename: string,
  label: string = "Document",
  directUrl?: string
): Promise<boolean> => {
  try {
    const token = localStorage.getItem("token");
    const isFullUrl =
      endpointOrUrl.startsWith("http://") || endpointOrUrl.startsWith("https://");
    const fullUrl = isFullUrl
      ? endpointOrUrl
      : `${API_BASE}${endpointOrUrl.startsWith("/") ? "" : "/"}${endpointOrUrl}`;

    const headers: Record<string, string> = {};
    if (token) {
      headers["Authorization"] = `Bearer ${token}`;
    }

    let response: Response;
    try {
      response = await fetch(fullUrl, { headers });
    } catch (fetchErr) {
      // If endpoint call fails on network error and directUrl exists, try direct fallback
      if (directUrl) {
        return await downloadFromDirectUrl(directUrl, fallbackFilename, label);
      }
      throw fetchErr;
    }

    if (response.status === 401) {
      localStorage.removeItem("token");
      toast.error("Session expired. Please login again.");
      window.location.href = "/";
      return false;
    }

    if (!response.ok) {
      if (directUrl && !isFullUrl) {
        return await downloadFromDirectUrl(directUrl, fallbackFilename, label);
      }
      throw new Error(`Failed to download ${label} (${response.status})`);
    }

    // Determine filename from Content-Disposition header if provided
    let filename = fallbackFilename;
    const disposition = response.headers.get("Content-Disposition");
    if (disposition) {
      const utfMatch = disposition.match(/filename\*=UTF-8''([^;]+)/i);
      if (utfMatch && utfMatch[1]) {
        filename = decodeURIComponent(utfMatch[1]);
      } else {
        const standardMatch = disposition.match(/filename=["']?([^"';]+)["']?/i);
        if (standardMatch && standardMatch[1]) {
          filename = standardMatch[1].trim();
        }
      }
    }

    const blob = await response.blob();
    triggerBlobDownload(blob, filename);

    toast.success(`${label} downloaded successfully.`);
    return true;
  } catch (error) {
    console.error(`Error downloading ${label}:`, error);
    toast.error(`Error downloading ${label}.`);
    return false;
  }
};

const downloadFromDirectUrl = async (
  directUrl: string,
  filename: string,
  label: string
): Promise<boolean> => {
  try {
    const res = await fetch(directUrl);
    if (!res.ok) throw new Error("Fallback download failed");
    const blob = await res.blob();
    triggerBlobDownload(blob, filename);
    toast.success(`${label} downloaded successfully.`);
    return true;
  } catch (err) {
    console.error(`Direct download failed for ${label}:`, err);
    toast.error(`Error downloading ${label}.`);
    return false;
  }
};

const triggerBlobDownload = (blob: Blob, filename: string) => {
  const blobUrl = window.URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = blobUrl;
  link.setAttribute("download", filename);
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.URL.revokeObjectURL(blobUrl);
};

export const downloadResumeFile = (
  resumeId: string,
  candidateName: string,
  directUrl?: string
) => {
  const fallback = formatDownloadFilename(candidateName, "Resume");
  return downloadDocument(`/resume/${resumeId}/download`, fallback, "Resume", directUrl);
};

export const downloadScreeningReportFile = (
  resumeId: string,
  candidateName: string,
  directUrl?: string
) => {
  const fallback = formatDownloadFilename(candidateName, "Screening_Report");
  return downloadDocument(
    `/screening-report/${resumeId}/download`,
    fallback,
    "Screening Report",
    directUrl
  );
};

export const downloadInterviewReportFile = (
  resumeId: string,
  candidateName: string,
  directUrl?: string
) => {
  const fallback = formatDownloadFilename(candidateName, "Interview_Report");
  return downloadDocument(
    `/interview-report/${resumeId}/download`,
    fallback,
    "Interview Report",
    directUrl
  );
};

export const downloadJdFile = (
  jdId: string,
  roleName?: string,
  directUrl?: string
) => {
  const fallback = formatDownloadFilename(roleName || "Role", "JD");
  return downloadDocument(`/jd/${jdId}/download`, fallback, "Job Description", directUrl);
};
