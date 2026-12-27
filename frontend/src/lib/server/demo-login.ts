/** Whether this server offers the one-click demo sign-in. Never in production. */
export function demoLoginOn(env: { DEMO_LOGIN?: string; NODE_ENV?: string }): boolean {
  return env.DEMO_LOGIN === 'true' && env.NODE_ENV !== 'production';
}
