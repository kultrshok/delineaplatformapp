# Delinea Platform Secret Server

Secret Server actions for Falcon Fusion SOAR. The app signs in through the Delinea Platform with OAuth2 client credentials (scope `xpmheadless`) and calls the Secret Server vault with that token. It replaces the older Secret Server app, which signed in to Secret Server directly with a username and password.

## Contents

- [Prerequisites](#prerequisites)
- [Install settings](#install-settings)
- [Provided components](#provided-components)
- [Troubleshooting](#troubleshooting)

## Prerequisites

1. **Delinea Platform:** create a role with the required permissions (Access > Roles), a group that holds it (Access > Groups) and a service user in that group.
2. **Secret Server:** grant the service user the roles and folder permissions for the actions to be used. Grant read-only access first.
3. **Vault host:** shown under Platform Settings > Secret Server Connection.

## Install settings

| Field | Value |
|---|---|
| platformHost | Platform tenant host (`<tenant>.delinea.app`), without `https://`. |
| vaultHost | Secret Server vault host (`<vault>.secretservercloud.com`), without `https://`. |
| Client ID | Service user name |
| Client secret | Service user password |

> [!NOTE]
> Service users start with no permissions. The settings can be changed later under App catalog > this app > Modify settings.

## Provided components

- **Fusion SOAR actions** (25): advanced settings (list, create, update, delete), users (list, get, create, update, delete), application account lookup, app clients (list, get, create, revoke), folders (list, look up, get, create, update, delete), secrets (look up, search), directory sync (AD sync, sync now, status). Every action name starts with "Delinea".
- **Workflows** (on demand): Delinea Connection Check, Delinea Lookup Secrets, Delinea Create Folder.
- **Delinea Console page:** a connection test and name lookups for secrets and folders. It shows IDs and names only.

## Troubleshooting

- **401 or "Authentication failed or expired token":** wrong client ID or secret, wrong Platform host, or the token request was refused (scope).
- **403:** the service user is missing a Secret Server permission for that action.
- **404:** wrong vault host.
