defmodule MixHomeLab.MixProject do
  use Mix.Project

  def project do
    [
      app: :mix_home_lab,
      version: "0.1.0",
      deps: [
        {:erl_dep, path: "vendor/erl_dep", manager: :rebar3}
      ]
    ]
  end
end
