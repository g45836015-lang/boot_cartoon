// Cloudflare Worker gratuito para disparar a Fábrica 3D sem perder cron no GitHub Actions
const GITHUB_REPO = "SEU_USUARIO/SEU_REPO_3D";

function resolveCronTarget(cron) {
  if (/^\d+\s+23\s+\*\s+\*\s+(0|7|sun)$/i.test(cron)) {
    return { workflow: "weekly_optimizer.yml", inputs: { channel: "all" } };
  }
  if (/^\d+\s+14\s+\*\s+\*\s+\*$/i.test(cron)) {
    return { workflow: "daily_3d_factory.yml", inputs: { channel: "all" } };
  }
  throw new Error(`Cron não mapeado: ${cron}`);
}

async function triggerWorkflow(env, workflow, inputs) {
  const res = await fetch(
    `https://api.github.com/repos/${GITHUB_REPO}/actions/workflows/${workflow}/dispatches`,
    {
      method: "POST",
      headers: {
        Authorization: `Bearer ${env.GITHUB_TOKEN}`,
        Accept: "application/vnd.github+json",
        "User-Agent": "cartoon-3d-cron-worker",
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ ref: "main", inputs }),
    }
  );
  if (!res.ok) {
    throw new Error(`GitHub dispatch ${workflow} falhou: ${res.status} ${await res.text()}`);
  }
}

export default {
  async scheduled(event, env) {
    const target = resolveCronTarget(event.cron);
    await triggerWorkflow(env, target.workflow, target.inputs);
  },
  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.searchParams.get("key") !== env.TEST_KEY) {
      return new Response("OK", { status: 200 });
    }
    const job = url.searchParams.get("job") || "daily";
    const channel = url.searchParams.get("channel") || "all";
    if (job === "weekly") {
      await triggerWorkflow(env, "weekly_optimizer.yml", { channel });
      return new Response("Disparado weekly_optimizer.yml", { status: 200 });
    }
    await triggerWorkflow(env, "daily_3d_factory.yml", { channel });
    return new Response(`Disparado daily_3d_factory.yml (${channel})`, { status: 200 });
  },
};
