import { apiDelete, apiGet, apiPost } from "./client";
import type { Device, DeviceCreate } from "./types";

export function listDevices(): Promise<Device[]> {
  return apiGet<Device[]>("/api/devices");
}

export function createDevice(payload: DeviceCreate): Promise<Device> {
  return apiPost<DeviceCreate, Device>("/api/devices", payload);
}

export function deleteDevice(deviceId: string): Promise<void> {
  return apiDelete(`/api/devices/${encodeURIComponent(deviceId)}`);
}