from pathlib import Path
import matplotlib.pyplot as plt

def create_pie_chart(
    labels: list,
    values: list,
    output_path: str | Path,
    *,
    title: str = "Pie Chart",
    figsize: tuple[int, int] = (8, 8),
    dpi: int = 300,
    colors: list[str] | None = None,
    explode: list[float] | None = None,
    autopct: str = "%1.1f%%",
    startangle: int = 90,
    shadow: bool = False,
    counterclock: bool = True,
    wedgeprops: dict | None = None,
    textprops: dict | None = None,
    show: bool = False,
) -> Path:
    """
    Create a pie chart and save it as a PNG.

    Args:
        labels: Labels for each slice.
        values: Values for each slice.
        output_path: PNG output path.
        title: Chart title.
        figsize: Figure size.
        dpi: Image resolution.
        colors: Slice colors.
        explode: Offset each slice from the center.
        autopct: Percentage label format.
        startangle: Starting angle of the pie.
        shadow: Whether to draw a shadow.
        counterclock: Draw slices counterclockwise.
        wedgeprops: Properties for wedge styling.
        textprops: Properties for text styling.
        show: Display chart.

    Returns:
        Path to the saved PNG.
    """
    if len(labels) != len(values):
        raise ValueError("labels and values must have the same length.")

    if len(labels) == 0:
        raise ValueError("labels and values cannot be empty.")

    if any(v < 0 for v in values):
        raise ValueError("Pie chart values must be non-negative.")

    if sum(values) == 0:
        raise ValueError("The sum of values must be greater than zero.")

    if explode is not None and len(explode) != len(values):
        raise ValueError("explode must have the same length as values.")

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    plt.figure(figsize=figsize)

    plt.pie(
        values,
        labels=labels,
        colors=colors,
        explode=explode,
        autopct=autopct,
        startangle=startangle,
        shadow=shadow,
        counterclock=counterclock,
        wedgeprops=wedgeprops,
        textprops=textprops,
    )

    # Make pie circular
    plt.axis("equal")

    plt.title(title)

    plt.tight_layout()
    plt.savefig(output_path, dpi=dpi, bbox_inches="tight")

    if show:
        plt.show()

    plt.close()

    return output_path