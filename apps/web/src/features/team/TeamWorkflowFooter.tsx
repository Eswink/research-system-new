import styles from "../shared/LivePage.module.css";

/** 团队页底部提示（GOAL-125：从 ``TeamPage`` 抽出以守每文件 300 行的软上限）。 */
export function TeamWorkflowFooter({ zh }: { zh: boolean }) {
  return (
    <>
      <p className={styles.notice}>
        {zh
          ? "保存绑定不会重写冻结 Manifest，也不代表预检通过。后续运行请在协议编辑器重新编译并预检。"
          : [
              "Saving bindings does not rewrite frozen manifests or imply preflight ",
              "success. Compile and preflight again in the protocol editor.",
            ].join("")}
      </p>
      <a href="#/plan/protocol" className="btn">
        {zh ? "进入协议与预检" : "Open protocol and preflight"} →
      </a>
    </>
  );
}
