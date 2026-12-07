defmodule Tiny.MixProject do
  use Mix.Project

  def project do
    [
      app: :tiny,
      version: "1.0.0",
      description: "Tiny helpers.",
      source_url: "https://github.com/example/tiny",
      deps: [{:jason, "~> 1.4"}]
    ]
  end
end
