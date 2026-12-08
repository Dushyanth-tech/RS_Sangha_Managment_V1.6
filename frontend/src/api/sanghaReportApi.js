import api from "./axiosInstance";

export const fetchReportSanghas = (options = {}) =>
  api.get("/resolutions/sanghas", options);

export const fetchReportMembers = (sanghaId, options = {}) =>
  api.get(`/resolutions/sanghas/${sanghaId}/members`, options);

export const fetchResolutionRecords = (filters, options = {}) =>
  api.get("/reports/resolution-records", { ...options, params: filters });

export const updateResolutionRecord = (recordId, payload) =>
  api.put(`/reports/resolution-records/${recordId}`, payload);

export const downloadResolutionReport = (filters, search) =>
  api.get("/reports/resolution-records/export", {
    params: { ...filters, search },
    responseType: "blob",
  });
