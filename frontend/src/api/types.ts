export type DeviceType = "router" | "switch" | "server";
export type DeviceStatus = "online" | "offline";

export interface Device {
  device_id: string;
  name: string;
  device_type: DeviceType;
  ip_address: string;
  status: DeviceStatus;
  location: string | null;
}

export interface DeviceCreate {
  name: string;
  device_type: DeviceType;
  ip_address: string;
  status?: DeviceStatus;
  location?: string | null;
}

export interface HealthStatus {
  status: "ok";
}