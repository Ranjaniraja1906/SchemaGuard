import axios from "axios";

const API_BASE = "http://127.0.0.1:8000";

const api = axios.create({
  baseURL: API_BASE,
  timeout: 15000,
});

export const testConnection = async () =>
  (await api.get("/api/connection/test")).data;

export const fetchTableRecords = async (tableName, limit = 20, offset = 0) =>
  (
    await api.get(`/api/tables/${tableName}/records`, {
      params: { limit, offset },
    })
  ).data;

export const fetchLiveSchema = async () =>
  (await api.get("/api/schema/live")).data;

export const fetchLiveDependencies = async () =>
  (await api.get("/api/schema/dependencies/live")).data;

export const compareLiveWithSql = async (sql) =>
  (await api.post("/api/data/analyze-sql", { sql }, { timeout: 120000 })).data;
