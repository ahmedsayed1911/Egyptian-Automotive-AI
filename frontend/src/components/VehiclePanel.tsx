import { CarFront, Check, ChevronDown, LoaderCircle } from "lucide-react";
import { useEffect, useState } from "react";
import type { VehicleInput } from "../types";

const emptyVehicle: VehicleInput = {
  make: "",
  model: "",
  year: "",
  engine: "",
  fuel_type: "",
  transmission: "",
  mileage: "",
};

interface VehiclePanelProps {
  vehicle: Record<string, string>;
  onSave: (vehicle: VehicleInput) => Promise<void>;
  disabled?: boolean;
}

export function VehiclePanel({ vehicle, onSave, disabled = false }: VehiclePanelProps) {
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState<VehicleInput>({ ...emptyVehicle, ...vehicle });
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);

  useEffect(() => setForm({ ...emptyVehicle, ...vehicle }), [vehicle]);

  const update = (key: keyof VehicleInput, value: string) => {
    setSaved(false);
    setForm((current) => ({ ...current, [key]: value }));
  };

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    setSaving(true);
    try {
      await onSave(form);
      setSaved(true);
    } finally {
      setSaving(false);
    }
  };

  const summary = [vehicle.make, vehicle.model, vehicle.year].filter(Boolean).join(" · ");

  return (
    <aside className={`vehicle-panel ${open ? "vehicle-panel--open" : ""}`}>
      <button
        type="button"
        className="vehicle-panel__toggle"
        onClick={() => setOpen((value) => !value)}
        aria-expanded={open}
        aria-controls="vehicle-form"
      >
        <span className="vehicle-panel__icon" aria-hidden="true">
          <CarFront size={21} />
        </span>
        <span>
          <strong>بيانات العربية</strong>
          <small>{summary || "اختيارية، وبتساعد في فهم السياق"}</small>
        </span>
        <ChevronDown className="vehicle-panel__chevron" size={19} aria-hidden="true" />
      </button>

      {open && (
        <form id="vehicle-form" className="vehicle-form" onSubmit={submit}>
          <div className="field-grid">
            <label>
              الماركة
              <input
                value={form.make}
                onChange={(event) => update("make", event.target.value)}
                placeholder="مثال: نيسان"
                maxLength={80}
              />
            </label>
            <label>
              الموديل
              <input
                value={form.model}
                onChange={(event) => update("model", event.target.value)}
                placeholder="مثال: صني"
                maxLength={80}
              />
            </label>
            <label>
              سنة الصنع
              <input
                inputMode="numeric"
                value={form.year}
                onChange={(event) => update("year", event.target.value)}
                placeholder="2019"
                maxLength={12}
              />
            </label>
            <label>
              المحرك
              <input
                value={form.engine}
                onChange={(event) => update("engine", event.target.value)}
                placeholder="1600 سي سي"
                maxLength={80}
              />
            </label>
            <label>
              نوع الوقود
              <select
                value={form.fuel_type}
                onChange={(event) => update("fuel_type", event.target.value)}
              >
                <option value="">غير محدد</option>
                <option value="بنزين">بنزين</option>
                <option value="ديزل">ديزل</option>
                <option value="غاز">غاز</option>
                <option value="كهرباء">كهرباء</option>
                <option value="هجين">هجين</option>
              </select>
            </label>
            <label>
              ناقل الحركة
              <select
                value={form.transmission}
                onChange={(event) => update("transmission", event.target.value)}
              >
                <option value="">غير محدد</option>
                <option value="أوتوماتيك">أوتوماتيك</option>
                <option value="مانيوال">مانيوال</option>
                <option value="CVT">CVT</option>
              </select>
            </label>
            <label className="field-grid__wide">
              العداد التقريبي
              <input
                value={form.mileage}
                onChange={(event) => update("mileage", event.target.value)}
                placeholder="مثال: 120 ألف كم"
                maxLength={40}
              />
            </label>
          </div>
          <button className="save-vehicle" type="submit" disabled={disabled || saving}>
            {saving ? (
              <LoaderCircle className="spin" size={17} aria-hidden="true" />
            ) : (
              <Check size={17} aria-hidden="true" />
            )}
            {saved ? "اتحفظت" : saving ? "بيتحفظ…" : "حفظ البيانات"}
          </button>
        </form>
      )}
    </aside>
  );
}
