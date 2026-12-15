import { useMemo } from 'react';

type Folder = { folders: Map<string, Folder>; files: Map<string, string> };
function folder(): Folder {
  return { folders: new Map(), files: new Map() };
}

export default function FileTree({ paths, selected, filter, select }: {
  paths: string[]; selected?: string; filter: string; select: (path: string) => void;
}) {
  const root = useMemo(() => {
    const root = folder();
    const query = filter.toLowerCase();
    for (const path of paths) {
      if (!path.toLowerCase().includes(query)) continue;
      const parts = path.split('/');
      const name = parts.pop()!;
      let current = root;
      for (const part of parts) {
        if (!current.folders.has(part)) current.folders.set(part, folder());
        current = current.folders.get(part)!;
      }
      current.files.set(name, path);
    }
    return root;
  }, [paths, filter]);

  function entries(node: Folder, prefix: string) {
    return <>
      {Array.from(node.folders, ([name, child]) => {
        const path = `${prefix}${name}/`;
        return <li key={path}><details open={!!filter || !!selected?.startsWith(path)}>
          <summary>{name}</summary><ul>{entries(child, path)}</ul>
        </details></li>;
      })}
      {Array.from(node.files, ([name, path]) => <li key={path}>
        <button aria-pressed={selected === path} title={path} onClick={() => select(path)}>{name}</button>
      </li>)}
    </>;
  }
  return <ul aria-label="Indexed files" className="repo-tree" key={filter}>{entries(root, '')}</ul>;
}
