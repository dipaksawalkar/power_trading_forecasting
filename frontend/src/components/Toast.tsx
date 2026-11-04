import { createContext, ReactNode, useCallback, useContext, useState } from "react";
import { CheckCircle2, Info, XCircle } from "lucide-react";

type Kind = "success" | "error" | "info";
interface Item { id: number; kind: Kind; text: string }
const Ctx = createContext<(kind: Kind, text: string) => void>(() => {});
export const useNotify = () => useContext(Ctx);

export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<Item[]>([]);
  const notify = useCallback((kind: Kind, text: string) => {
    const id = Date.now() + Math.random();
    setItems((s) => [...s, { id, kind, text }]);
    setTimeout(() => setItems((s) => s.filter((i) => i.id !== id)), 5000);
  }, []);
  const icon = { success: <CheckCircle2 size={18} className="text-good" />, error: <XCircle size={18} className="text-bad" />, info: <Info size={18} className="text-forecast" /> };
  return (
    <Ctx.Provider value={notify}>
      {children}
      <div className="fixed bottom-4 right-4 z-50 flex w-[min(380px,90vw)] flex-col gap-2 no-print">
        {items.map((i) => (
          <div key={i.id} className="flex items-start gap-3 rounded-lg border border-line bg-panel2 p-3 text-sm shadow-xl">
            {icon[i.kind]}<span>{i.text}</span>
          </div>
        ))}
      </div>
    </Ctx.Provider>
  );
}
