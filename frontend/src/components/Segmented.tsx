// A row of mutually exclusive buttons (language, theme).
interface Option<T> {
  value: T;
  label: string;
}

export function Segmented<T extends string>(props: { options: Option<T>[]; value: T; onChange: (value: T) => void }) {
  return (
    <div className="segmented">
      {props.options.map((option) => (
        <button
          key={option.value}
          type="button"
          aria-pressed={option.value === props.value}
          onClick={() => props.onChange(option.value)}
        >
          {option.label}
        </button>
      ))}
    </div>
  );
}
