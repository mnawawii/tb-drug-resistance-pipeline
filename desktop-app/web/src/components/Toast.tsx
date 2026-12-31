import React, { createContext, useCallback, useContext, useState } from "react";

export type ToastKind = "ok" | "info" | "err";

interface ToastItem {
  id: number;
  message: string;
  kind: ToastKind;
}

interface ToastCtx {
  showToast: (message: string, kind?: ToastKind) => void;
}

const Ctx = createContext<ToastCtx>({ showToast: () => {} });

let nextToastId = 1;

export const ToastProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [items, setItems] = useState<ToastItem[]>([]);

  const showToast = useCallback((message: string, kind: ToastKind = "ok") => {
    const id = nextToastId++;
    setItems((prev) => [...prev.slice(-3), { id, message, kind }]);
    setTimeout(() => {
      setItems((prev) => prev.filter((x) => x.id !== id));
    }, 3400);
  }, []);

  return (
    <Ctx.Provider value={{ showToast }}>
      {children}
      {items.length > 0 && (
        <div
          className="no-print"
          role="status"
          aria-live="polite"
          style={{
            position: "fixed",
            right: 22,
            bottom: 22,
            zIndex: 90,
            display: "flex",
            flexDirection: "column",
            gap: 8,
            pointerEvents: "none",
          }}
        >
          {items.map((item) => {
            const borderCol =
              item.kind === "err" ? "var(--err)" : item.kind === "info" ? "var(--accent)" : "var(--ok)";
            return (
              <div
                key={item.id}
                style={{
                  pointerEvents: "auto",
                  background: "#141413",
                  color: "#ffffff",
                  borderLeft: `3px solid ${borderCol}`,
                  borderRadius: 6,
                  padding: "10px 14px",
                  fontSize: 12.5,
                  fontWeight: 500,
                  maxWidth: 380,
                  boxShadow: "0 8px 24px rgba(0, 0, 0, 0.2)",
                  lineHeight: 1.45,
                }}
              >
                {item.message}
              </div>
            );
          })}
        </div>
      )}
    </Ctx.Provider>
  );
};

export function useToast() {
  return useContext(Ctx);
}
