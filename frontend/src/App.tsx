import {
  Activity,
  AlertCircle,
  ArrowUpRight,
  LoaderCircle,
  Plus,
  RefreshCw,
  Search,
  Server,
  Trash2,
} from "lucide-react";
import { useEffect, useState } from "react";

import { ApiError } from "./api/client";
import { createDevice, deleteDevice, listDevices } from "./api/devices";
import { getHealth } from "./api/health";
import type { Device, DeviceCreate, DeviceType } from "./api/types";

type DeviceForm = {
  name: string;
  device_type: DeviceType;
  ip_address: string;
  location: string;
};

const initialForm: DeviceForm = {
  name: "",
  device_type: "router",
  ip_address: "",
  location: "",
};

function errorText(error: unknown): string {
  if (error instanceof ApiError) {
    return error.message;
  }
  return error instanceof Error ? error.message : "Something went wrong.";
}

function isIpv4(value: string): boolean {
  const octets = value.split(".");
  return (
    octets.length === 4 &&
    octets.every(
      (octet) => /^\d{1,3}$/.test(octet) && Number(octet) >= 0 && Number(octet) <= 255,
    )
  );
}

function App() {
  const [devices, setDevices] = useState<Device[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  const [health, setHealth] = useState<"checking" | "online" | "offline">("checking");
  const [healthError, setHealthError] = useState("");
  const [form, setForm] = useState<DeviceForm>(initialForm);
  const [formError, setFormError] = useState("");
  const [isCreating, setIsCreating] = useState(false);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [deleteError, setDeleteError] = useState("");
  const [query, setQuery] = useState("");

  async function refreshDevices(): Promise<boolean> {
    setIsLoading(true);
    setLoadError("");
    try {
      setDevices(await listDevices());
      return true;
    } catch (error) {
      setLoadError(errorText(error));
      return false;
    } finally {
      setIsLoading(false);
    }
  }

  useEffect(() => {
    void refreshDevices();

    let active = true;
    async function checkHealth() {
      setHealth("checking");
      setHealthError("");
      try {
        await getHealth();
        if (active) setHealth("online");
      } catch (error) {
        if (active) {
          setHealth("offline");
          setHealthError(errorText(error));
        }
      }
    }

    void checkHealth();
    const intervalId = window.setInterval(checkHealth, 30_000);
    return () => {
      active = false;
      window.clearInterval(intervalId);
    };
  }, []);

  const filteredDevices = devices.filter((device) => {
    const searchable = [
      device.name,
      device.ip_address,
      device.device_type,
      device.status,
      device.location ?? "",
    ]
      .join(" ")
      .toLowerCase();
    return searchable.includes(query.trim().toLowerCase());
  });
  const onlineCount = devices.filter((device) => device.status === "online").length;
  const offlineCount = devices.length - onlineCount;

  async function handleCreate(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setFormError("");

    const name = form.name.trim();
    const ipAddress = form.ip_address.trim();
    if (!name) {
      setFormError("Enter a device name.");
      return;
    }
    if (!isIpv4(ipAddress)) {
      setFormError("Enter a valid IPv4 address, for example 192.168.1.10.");
      return;
    }

    const payload: DeviceCreate = {
      name,
      device_type: form.device_type,
      ip_address: ipAddress,
      location: form.location.trim() || null,
    };

    setIsCreating(true);
    try {
      await createDevice(payload);
      setForm(initialForm);
      await refreshDevices();
    } catch (error) {
      setFormError(errorText(error));
    } finally {
      setIsCreating(false);
    }
  }

  async function handleDelete(device: Device) {
    if (!window.confirm(`Remove ${device.name} from the device registry?`)) return;
    setDeleteError("");
    setDeletingId(device.device_id);
    try {
      await deleteDevice(device.device_id);
      setDevices((current) => current.filter((item) => item.device_id !== device.device_id));
    } catch (error) {
      setDeleteError(errorText(error));
    } finally {
      setDeletingId(null);
    }
  }

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <a className="brand" href="#top" aria-label="Netpulse home">
          <span className="brand-mark"><Activity size={19} strokeWidth={2.5} /></span>
          <span>netpulse</span>
        </a>
        <div className="workspace-label">NETWORK OPS</div>
        <nav className="side-nav" aria-label="Main navigation">
          <a className="nav-item active" href="#devices">
            <Server size={17} />
            <span>Devices</span>
            <span className="nav-count">{devices.length}</span>
          </a>
        </nav>
        <div className="sidebar-bottom">
          <div className="sidebar-rule" />
          <div className="environment-mark"><span /> LOCAL ENVIRONMENT</div>
          <div className="sidebar-version">NETPULSE / DEVICE REGISTRY</div>
        </div>
      </aside>

      <main className="main-area" id="top">
        <header className="topbar">
          <div className="breadcrumb"><span>Network operations</span><span className="crumb-divider">/</span><strong>Devices</strong></div>
          <div className="topbar-actions">
            <div className={`health-pill health-${health}`} title={healthError || "Backend health check"}>
              <span className="health-dot" />
              {health === "checking" ? "Checking API" : health === "online" ? "API connected" : "API unavailable"}
            </div>
            <a className="docs-link" href={`${import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000"}/docs`} target="_blank" rel="noreferrer">
              API docs <ArrowUpRight size={14} />
            </a>
          </div>
        </header>

        <div className="content" id="devices">
          <section className="page-heading">
            <div>
              <div className="eyebrow">INVENTORY / LIVE VIEW</div>
              <h1>Device registry</h1>
              <p className="page-subtitle">Monitor and maintain the devices connected to your network.</p>
            </div>
            <button className="button button-secondary refresh-button" onClick={() => void refreshDevices()} disabled={isLoading}>
              <RefreshCw size={15} className={isLoading ? "spin" : ""} />
              Refresh
            </button>
          </section>

          {health === "offline" && (
            <div className="notice notice-warning" role="status">
              <AlertCircle size={17} />
              <span>Backend is unavailable. Check that FastAPI is running on the configured API URL.</span>
            </div>
          )}

          <section className="metrics" aria-label="Device summary">
            <div className="metric metric-total">
              <span className="metric-label">TOTAL DEVICES</span>
              <strong>{isLoading ? "--" : devices.length.toString().padStart(2, "0")}</strong>
              <span className="metric-foot">Registered endpoints</span>
            </div>
            <div className="metric metric-online">
              <span className="metric-label">ONLINE</span>
              <strong>{isLoading ? "--" : onlineCount.toString().padStart(2, "0")}</strong>
              <span className="metric-foot"><span className="tiny-dot online-dot" /> Reporting normally</span>
            </div>
            <div className="metric metric-offline">
              <span className="metric-label">OFFLINE</span>
              <strong>{isLoading ? "--" : offlineCount.toString().padStart(2, "0")}</strong>
              <span className="metric-foot"><span className="tiny-dot offline-dot" /> Needs attention</span>
            </div>
            <div className="metric-aside">
              <span className="live-indicator"><span /> LIVE</span>
              <span>Updates every 30 seconds</span>
            </div>
          </section>

          <div className="workspace-grid">
            <section className="form-panel" aria-labelledby="register-heading">
              <div className="panel-heading">
                <div className="panel-icon"><Plus size={17} /></div>
                <div>
                  <h2 id="register-heading">Register device</h2>
                  <p>Add an endpoint to your inventory</p>
                </div>
              </div>

              <form className="device-form" onSubmit={handleCreate}>
                <label className="field-label" htmlFor="device-name">Device name</label>
                <input
                  id="device-name"
                  name="name"
                  value={form.name}
                  onChange={(event) => setForm({ ...form, name: event.target.value })}
                  placeholder="e.g. Core router"
                  required
                  maxLength={255}
                />

                <label className="field-label" htmlFor="device-type">Device type</label>
                <select
                  id="device-type"
                  name="device_type"
                  value={form.device_type}
                  onChange={(event) => setForm({ ...form, device_type: event.target.value as DeviceType })}
                >
                  <option value="router">Router</option>
                  <option value="switch">Switch</option>
                  <option value="server">Server</option>
                </select>

                <label className="field-label" htmlFor="device-ip">IPv4 address</label>
                <input
                  id="device-ip"
                  name="ip_address"
                  value={form.ip_address}
                  onChange={(event) => setForm({ ...form, ip_address: event.target.value })}
                  placeholder="192.168.1.10"
                  inputMode="decimal"
                  autoComplete="off"
                  required
                />

                <label className="field-label" htmlFor="device-location">Location <span className="optional-label">OPTIONAL</span></label>
                <input
                  id="device-location"
                  name="location"
                  value={form.location}
                  onChange={(event) => setForm({ ...form, location: event.target.value })}
                  placeholder="e.g. Server room"
                  maxLength={255}
                />

                {formError && <p className="inline-error" role="alert">{formError}</p>}
                <button className="button button-primary submit-button" type="submit" disabled={isCreating}>
                  {isCreating ? <LoaderCircle size={16} className="spin" /> : <Plus size={16} />}
                  {isCreating ? "Registering..." : "Register device"}
                </button>
              </form>
              <div className="form-footnote">New devices are registered with an online status.</div>
            </section>

            <section className="table-panel" aria-labelledby="inventory-heading">
              <div className="table-header">
                <div>
                  <div className="table-title-row">
                    <h2 id="inventory-heading">All devices</h2>
                    <span className="result-count">{filteredDevices.length}</span>
                  </div>
                  <p>Review and manage registered endpoints</p>
                </div>
                <label className="search-box">
                  <Search size={16} />
                  <input
                    type="search"
                    placeholder="Search devices"
                    value={query}
                    onChange={(event) => setQuery(event.target.value)}
                    aria-label="Search devices"
                  />
                  {query && <button type="button" className="clear-search" onClick={() => setQuery("")} aria-label="Clear search">×</button>}
                </label>
              </div>

              {loadError && (
                <div className="notice notice-error" role="alert">
                  <AlertCircle size={17} />
                  <span>{loadError}</span>
                  <button className="text-button" onClick={() => void refreshDevices()}>Try again</button>
                </div>
              )}
              {deleteError && <div className="notice notice-error" role="alert"><AlertCircle size={17} /><span>{deleteError}</span></div>}

              <div className="table-scroll">
                <table>
                  <thead>
                    <tr>
                      <th>DEVICE</th>
                      <th>TYPE</th>
                      <th>IP ADDRESS</th>
                      <th>LOCATION</th>
                      <th>STATUS</th>
                      <th><span className="sr-only">ACTIONS</span></th>
                    </tr>
                  </thead>
                  <tbody>
                    {isLoading ? (
                      <tr><td className="table-state" colSpan={6}><LoaderCircle size={18} className="spin" /> Loading device inventory...</td></tr>
                    ) : filteredDevices.length === 0 ? (
                      <tr>
                        <td className="table-state empty-state" colSpan={6}>
                          <span className="empty-mark"><Server size={20} /></span>
                          <strong>{query ? "No matching devices" : "No devices registered"}</strong>
                          <span>{query ? "Try a different search term." : "Register your first device to start monitoring your network."}</span>
                        </td>
                      </tr>
                    ) : (
                      filteredDevices.map((device) => (
                        <tr key={device.device_id}>
                          <td>
                            <div className="device-cell">
                              <span className="device-mark"><Server size={16} /></span>
                              <span><strong>{device.name}</strong><small title={device.device_id}>ID {device.device_id.slice(0, 8)}</small></span>
                            </div>
                          </td>
                          <td><span className="type-label">{device.device_type}</span></td>
                          <td className="mono-cell">{device.ip_address}</td>
                          <td className="location-cell">{device.location || <span className="muted-value">Not set</span>}</td>
                          <td><span className={`device-status status-${device.status}`}><span />{device.status}</span></td>
                          <td className="action-cell">
                            <button
                              className="icon-button delete-button"
                              type="button"
                              title={`Delete ${device.name}`}
                              aria-label={`Delete ${device.name}`}
                              disabled={deletingId === device.device_id}
                              onClick={() => void handleDelete(device)}
                            >
                              {deletingId === device.device_id ? <LoaderCircle size={16} className="spin" /> : <Trash2 size={16} />}
                            </button>
                          </td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>
              <div className="table-footer">
                <span>Showing {filteredDevices.length} of {devices.length} devices</span>
                <span className="footer-health"><span className={`tiny-dot ${health === "online" ? "online-dot" : "offline-dot"}`} /> {health === "online" ? "Synced with API" : health === "checking" ? "Checking API" : "API disconnected"}</span>
              </div>
            </section>
          </div>
          <footer className="page-footer"><span>NETPULSE DEVICE REGISTRY</span><span>FASTAPI <b>·</b> REACT</span></footer>
        </div>
      </main>
    </div>
  );
}

export default App;