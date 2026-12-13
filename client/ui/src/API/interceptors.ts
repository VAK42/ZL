import { AxiosError, AxiosInstance } from "axios";
import { APIURL } from "./axios";
export function setupInterceptors(instance: AxiosInstance): AxiosInstance {
  instance.interceptors.request.use(
    (config) => {
      if (config.url && !/^https?:\/\//i.test(config.url)) {
        config.url = APIURL(config.url);
      }
      if (typeof FormData !== "undefined" && config.data instanceof FormData && config.headers) {
        delete config.headers["Content-Type"];
      }
      return config;
    },
    (error) => Promise.reject(error)
  );
  instance.interceptors.response.use(
    (response) => response,
    (error: AxiosError<{ code?: string; detail?: string; message?: string }>) => {
      if (typeof window !== "undefined") {
        if (error.response?.status === 403 && error.response?.data?.code === "licenseRequired") {
          window.dispatchEvent(
            new CustomEvent("zalo:licenseRequired", {
              detail: { reason: error.response?.data?.detail || "" },
            })
          );
        }
        if (process.env.NODE_ENV === "development") {
          const msg =
            error.response?.data?.detail ||
            error.response?.data?.message ||
            error.message;
          console.warn("[API Error]", error.config?.method?.toUpperCase(), error.config?.url, msg);
        }
      }
      return Promise.reject(error);
    }
  );
  return instance;
}