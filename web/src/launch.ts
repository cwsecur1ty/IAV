import { useCallback, useState } from "react";
import { api, errorMessage } from "./api";
import { href, navigate } from "./router";

/** POST /api/instances, then go to the new instance's page. */
export function useLaunch() {
  const [pending, setPending] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const launch = useCallback(async (lab: string, variant: string) => {
    setPending(lab);
    setError(null);
    try {
      const inst = await api.launch(lab, variant);
      navigate(href.instance(inst.id));
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setPending(null);
    }
  }, []);
  return { launch, pending, error, clearError: () => setError(null) };
}
