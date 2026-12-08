/** The sections of the profile page. The page lists them in its section navigation, and each profile component renders its own, so the ids and titles are stated once here. */
export const PROFILE_SECTIONS = {
  signIn: { id: 'signin', title: 'Sign-in' },
  emails: { id: 'emails', title: 'Email addresses' },
  roles: { id: 'roles', title: 'Role emails' },
  details: { id: 'details', title: 'Personal details' },
  resources: { id: 'resources', title: 'External resources' },
  nomcom: { id: 'nomcom', title: 'NomCom' }
} as const
