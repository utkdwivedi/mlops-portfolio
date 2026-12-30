# Infrastructure boundaries

## What ran

The serving environment is a single k3d node in Ubuntu WSL, with an OCI registry on Docker, a local Git bridge and a versioned Moto test store. The AWS provider tests use Terraform mock_provider, so they do not contact AWS, use a real IAM role or launch an instance. The Ansible host playbook passed syntax checks. A separate offline playbook compared the model digest and rendered the synchronization script with a shell syntax check. The GitHub workflow passed actionlint locally. No GitHub runner was started.

## Optional AWS design

The Terraform configuration describes an Amazon Linux 2023 x86-64 node, encrypted storage, an existing VPC and public subnet, a single administrator SSH address, versioned private S3 objects, an ECR repository with immutable tags, an EC2 instance profile and a GitHub OIDC role restricted to a named repository’s main branch. It expects an existing SSH key and GitHub OIDC identity provider. The included example values represent fixtures.

The budget resource describes a monthly account-level alert at 80 percent of a supplied threshold. It does not impose a spending cap. No costs were estimated for a particular account or region and no budget was created. The lab requires no billable resources.

The optional host playbook expects group oscillator_nodes and the node_config Terraform output plus a verified K3s binary checksum. It assumes AWS CLI v2 and a compatible host OS. It stages a checksum-verified object version, creates an immutable ConfigMap and refreshes a separate ECR pull credential with a timer. The host code has not been exercised against EC2.

The optional publish job is gated by explicit manual dispatch on main. It expects OSC_ROLE, OSC_REGION and OSC_ECR_REPOSITORY repository variables, permission to write the deployment commit, and prepared Flux and Kyverno controllers. A private Git source needs a read-only oscillator-git credential and the SOPS decryption reference expects oscillator-age in flux-system. The AWS Kustomization initially contains a pending ConfigMap only. A successful promotion would replace that placeholder with a digest-pinned HelmRelease. Do not assume these steps were deployed or that GitHub permissions and cloud integration have been validated.

## Offline checks

From infra/terraform, run terraform init -backend=false, terraform fmt -check -recursive, terraform validate and terraform test. The provider download needs network access on a fresh machine. No apply is required. From the repository root, run the following local checks with Ansible Core installed.

```bash
ansible-playbook --syntax-check -i 'oscillator_nodes,' infra/ansible/host.yml
ansible-playbook -i 'localhost,' infra/ansible/local.yml
actionlint
```

The syntax and fixture checks do not verify IAM authorization, image pulls from ECR or SSH access. No cloud credentials or Terraform state are included.
