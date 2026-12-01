# Local setup

Use VS Code on Windows with PowerShell, or WSL2 if preferred. Docker Desktop must be running Linux containers; k3d runs K3s nodes inside containers. Use one shell consistently and ensure its Docker context works. Verify prerequisites before installing anything.

- Git: https://git-scm.com/downloads
- Docker Desktop: https://docs.docker.com/desktop/setup/install/windows-install/
- k3d: https://k3d.io/stable/ (Windows installation options include Scoop or Chocolatey if already installed)
- kubectl: https://kubernetes.io/docs/tasks/tools/install-kubectl-windows/
- Helm: https://helm.sh/docs/intro/install/
- Python: https://www.python.org/downloads/ (use a supported version compatible with locked dependencies)
- Node.js: https://nodejs.org/ (use supported LTS compatible with Next.js)
- VS Code: https://code.visualstudio.com/

## First cluster (only after checking existing clusters/context)
```powershell
k3d cluster list
kubectl config current-context
k3d cluster create icam-lab --agents 1
kubectl config current-context
kubectl get nodes
```
Confirm the context is `k3d-icam-lab` before deploying or deleting anything. These are proposed commands, not executed here. If resources are constrained, use a single server without agents. Use `kubectl port-forward` bound to localhost for milestone 1; do not expose Keycloak admin ports publicly. To remove only this lab after work: `k3d cluster delete icam-lab` (deletes its cluster data).

## Version policy
Keycloak 26.8.2 is a documented candidate as of 2026-11-30; verify registry availability, security fixes and SCIM support before pinning. Pin dependencies and images (avoid latest), commit lock files; note actual versions in PROGRESS.md. Keep admin credentials in ignored local config or Kubernetes Secrets; synthetic lab-only values. Do not commit tokens, kubeconfigs or real credentials.

## Local checks
`python -m venv .venv` then `.venv\Scripts\Activate.ps1` (PowerShell; if execution policy blocks activation, use `.venv\Scripts\python.exe` directly). Use `python -m pytest` once tests are implemented. No requirements or package manifests yet: Claude should generate minimal pinned versions during the phase that needs them.
