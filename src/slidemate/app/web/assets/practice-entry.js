// Only feature lectures visible in this account's catalog.
export function practiceDemo(courses) {
  const choices = [
    ['corpus-list-01-5f80684e5b', l => l.title === 'Chapter_7.3', 'Eigenvectors · Chapter 7.3'],
    ['linear-algebra', l => l.id === 'vectors', 'Vectors and linear transformations'],
  ];
  for (const [id, matches, title] of choices) {
    const lecture = courses.find(c => c.id === id)?.lectures.find(matches);
    if (lecture) return { course: id, lecture, title };
  }
  return null;
}
