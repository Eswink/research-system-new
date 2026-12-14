import { useState } from "react";

import { api } from "../../api/client";
import type { ToolProviderRegistrationDto } from "../../api/types";
import { ErrorState } from "../../components/States";
import { useAsyncAction } from "../../hooks/useAsyncAction";
import styles from "../ops-view/OpsActions.module.css";

/**
 * 更新一条注册项的 pin（GOAL-20261214-125 EC-02）。
 *
 * `PATCH /tool-provider-registrations/{id}` 此前只有 client 方法与 barrel 键、无调用点。
 *
 * **只暴露 pin 一个字段**：其余字段（capabilities / effect_class / transport /
 * network_domains / health_check）改一个就动安全面，而这条 PATCH 的后端语义是
 * 「同一注册项的修订」——本轮的交付目标是「接得上」，不是「把治理面全铺开」。
 * 新 pin 同样必须是 `sha256:<hex>`；服务端拒绝可漂移字面量，原样呈现 detail。
 */
export function RegistrationPinUpdate({
  registration,
  zh,
  onDone,
}: {
  registration: ToolProviderRegistrationDto;
  zh: boolean;
  onDone: () => void;
}) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button
        type="button"
        className="btn sm ghost"
        data-testid={`registry-pin-open-${registration.id}`}
        onClick={() => {
          setOpen((current) => !current);
        }}
      >
        {open ? (zh ? "收起" : "Close") : zh ? "改 pin" : "Update pin"}
      </button>
      {open && (
        <PinForm
          registrationId={registration.id}
          current={registration.pinned_revision}
          zh={zh}
          onDone={onDone}
        />
      )}
    </>
  );
}

function PinForm({
  registrationId,
  current,
  zh,
  onDone,
}: {
  registrationId: string;
  current: string;
  zh: boolean;
  onDone: () => void;
}) {
  const [pin, setPin] = useState(current);
  const action = useAsyncAction(onDone);
  return (
    <span className={styles.row}>
      <input
        className="input mono"
        value={pin}
        aria-label={zh ? `新 pin（${registrationId}）` : `New pin (${registrationId})`}
        data-testid={`registry-pin-input-${registrationId}`}
        onChange={(event) => {
          setPin(event.target.value);
        }}
      />
      <button
        type="button"
        className="btn sm"
        data-testid={`registry-pin-submit-${registrationId}`}
        disabled={action.busy || pin.trim() === "" || pin.trim() === current}
        onClick={() => {
          action.run(() =>
            api.updateToolProviderRegistration(registrationId, { pinned_revision: pin.trim() }),
          );
        }}
      >
        {zh ? "保存 pin" : "Save pin"}
      </button>
      {action.error !== null && <ErrorState message={action.error} />}
    </span>
  );
}
