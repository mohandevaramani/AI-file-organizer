import { httpApi } from './http';

export const api = {
  getDashboard: async () => {
    const health = await httpApi.health().catch(() => null);
    const history = await httpApi.getHistory().catch(() => []);
    const subjects = await httpApi.getSubjects().catch(() => []);
    const totalMoved = history.reduce((acc, h) => acc + (h.moved_count || 0), 0);
    return {
      files: totalMoved,
      folders: subjects.length,
      history,
      subjects,
      ollama: health?.ollama
    };
  },
  getSubjects: () => httpApi.getSubjects(),
  getHistory: () => httpApi.getHistory(),
  undo: (sessionId: string) => httpApi.undo(sessionId)
};
