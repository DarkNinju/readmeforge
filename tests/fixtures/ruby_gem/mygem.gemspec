Gem::Specification.new do |spec|
  spec.name          = "mygem"
  spec.version       = "0.0.0"
  spec.authors       = ["Jane Doe", "John Roe"]
  spec.summary       = "A tiny gem."
  spec.homepage      = "https://github.com/jane/mygem"
  spec.license       = "MIT"
  spec.required_ruby_version = ">= 3.1"
  spec.add_dependency "thor", "~> 1.3"
  spec.add_development_dependency "rspec", "~> 3.12"
end
